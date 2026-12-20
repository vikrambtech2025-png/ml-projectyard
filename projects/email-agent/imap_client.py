"""Live Gmail access over IMAP with an app password (read-only).

Alternative to :mod:`email_client`'s OAuth path for users who cannot use the
Google Cloud console. It trades one security property for setup simplicity:

  * **OAuth** (``GmailSource``) stores a revocable, scope-limited token and
    never sees a password.
  * **IMAP** (this module) stores a Gmail *app password* in ``.env``.

What does NOT change: the mailbox is always opened with ``readonly=True`` and
messages are fetched with ``BODY.PEEK[]``. Together those mean the agent can
never set the ``\\Seen`` flag, move, or delete anything. Gmail's own app
password only grants mail access, and it can be revoked at any time.

Safety: message content is untrusted. This module only *extracts* it — it never
follows links, opens attachments, or acts on instructions found in a message.
"""

from __future__ import annotations

import email
import imaplib
import logging
import re
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime
from typing import Callable, List, Optional, Tuple

from config import Config
from email_client import EmailSource, EmailSourceError
from email_processor import EmailMessage, extract_anchors, strip_html

logger = logging.getLogger(__name__)

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993
#: Upper bound on how many messages one sweep ingests, mirroring the API path.
DEFAULT_MAX_MESSAGES = 200
#: Header/body signals that mean "this will never succeed without human action".
_AUTH_ERROR_MARKERS = (
    "authenticationfailed",
    "invalid credentials",
    "username and password not accepted",
    "application-specific password required",
    "invalid login",
    "auth",
)


def normalize_app_password(value: str) -> str:
    """Remove the spaces Google puts in an app password's display form.

    Google shows ``abcd efgh ijkl mnop``; the real password has no spaces.
    Users paste it either way, so both are accepted.
    """
    return re.sub(r"\s+", "", value or "")


def _decode_header(value: Optional[str]) -> str:
    """Decode an RFC2047 header into text; never raises on hostile input."""
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value))).strip()
    except Exception:
        return str(value).strip()


def _looks_like_auth_failure(message: str) -> bool:
    text = (message or "").lower()
    return any(marker in text for marker in _AUTH_ERROR_MARKERS)


def _to_iso(date_value: Optional[str]) -> str:
    """The sender's ``Date:`` header as ISO-8601 UTC, wall clock if unparsable.

    IMAP cannot see Gmail's server-assigned ``internalDate``, so unlike the API
    path the arrival time is not available here. The header is still recorded
    as ``sent_at``; ``received_at`` falls back to it and is only ever used for
    ordering and dedup, never as a trust signal.
    """
    if date_value:
        try:
            dt = parsedate_to_datetime(date_value)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
        except Exception:
            pass
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _body_from_message(parsed) -> Tuple[str, List[str], List[Tuple[str, str]]]:
    """Return ``(text, attachment_names, links)`` for a parsed RFC822 message."""
    text_parts: List[str] = []
    html_parts: List[str] = []
    attachments: List[str] = []
    for part in parsed.walk():
        if part.is_multipart():
            continue
        disposition = (part.get("Content-Disposition") or "").lower()
        filename = part.get_filename()
        if filename or "attachment" in disposition:
            attachments.append(_decode_header(filename) or "unnamed")
            continue
        ctype = (part.get_content_type() or "").lower()
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            charset = part.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, "replace")
        except Exception:
            continue
        if ctype == "text/plain":
            text_parts.append(decoded)
        else:
            html_parts.append(decoded)
    html_text = "\n".join(html_parts)
    links = extract_anchors(html_text) if html_text else []
    body = "\n".join(text_parts).strip()
    if not body and html_text:
        body = strip_html(html_text)
    return body.strip(), attachments, links


class ImapSource(EmailSource):
    """Live Gmail over IMAP+SSL, opened read-only."""

    name = "imap"

    def __init__(self, config: Config):
        self.config = config
        self._conn = None
        self._cursor_get: Optional[Callable] = None
        self._cursor_set: Optional[Callable] = None
        self.last_sweep: Optional[dict] = None

    # ------------------------------------------------------------------ #
    def set_cursor_store(self, get, set) -> None:
        self._cursor_get = get
        self._cursor_set = set

    def _read_cursor(self) -> Optional[str]:
        if self._cursor_get is None:
            return None
        try:
            # The scheduler wires an arity-0 getter for one opaque value.
            value = self._cursor_get()
        except Exception:
            return None
        return str(value) if value and str(value).isdigit() else None

    def _write_cursor(self, uid: str) -> None:
        if self._cursor_set is None:
            return
        try:
            self._cursor_set(str(uid))
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Could not persist the IMAP cursor: %s", exc)

    # ------------------------------------------------------------------ #
    def _connect(self):
        """Open a read-only session, or raise an actionable EmailSourceError."""
        if self._conn is not None:
            return self._conn
        address = (self.config.gmail_address or "").strip()
        password = normalize_app_password(self.config.gmail_app_password)
        if not address or not password:
            raise EmailSourceError(
                "GMAIL_ADDRESS / GMAIL_APP_PASSWORD are not set. Create an app "
                "password at https://myaccount.google.com/apppasswords and put "
                "it in .env (README section 5).",
                retryable=False,
            )
        try:
            conn = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        except Exception as exc:
            raise EmailSourceError(
                f"Could not reach {IMAP_HOST}:{IMAP_PORT} ({exc}).",
                retryable=True,
            ) from exc
        try:
            conn.login(address, password)
        except Exception as exc:
            try:
                conn.logout()
            except Exception:
                pass
            message = str(exc)
            if isinstance(exc, imaplib.IMAP4.error) or _looks_like_auth_failure(
                message
            ):
                raise EmailSourceError(
                    f"IMAP login failed for {address}: {message}. Check the "
                    "app password (it must be a Google app password, not your "
                    "normal account password) and that IMAP access is enabled.",
                    retryable=False,
                ) from exc
            raise EmailSourceError(
                f"IMAP login error: {message}", retryable=True
            ) from exc
        # read-only: the agent must never be able to modify the mailbox.
        try:
            status, _ = conn.select("INBOX", readonly=True)
        except Exception as exc:
            try:
                conn.logout()
            except Exception:
                pass
            raise EmailSourceError(
                f"Could not open INBOX read-only ({exc}).", retryable=True
            ) from exc
        if status != "OK":
            try:
                conn.logout()
            except Exception:
                pass
            raise EmailSourceError(
                f"Could not open INBOX read-only (status {status}).",
                retryable=True,
            )
        self._conn = conn
        return conn

    def _close(self) -> None:
        if self._conn is None:
            return
        try:
            self._conn.logout()
        except Exception:  # pragma: no cover - best effort
            pass
        self._conn = None

    def _invalidate(self) -> None:
        """Drop a broken session so the next cycle reconnects cleanly."""
        self._close()

    # ------------------------------------------------------------------ #
    def _uids_to_fetch(self, limit: int) -> List[str]:
        cursor = self._read_cursor()
        # Gmail UIDs are strictly increasing, so anything at or below the
        # cursor is already ingested. Without a cursor, sweep everything.
        criteria = f"{int(cursor) + 1}:*" if cursor else "ALL"
        # conn.uid("SEARCH", ...) sends "UID SEARCH ..." on the wire. Passing
        # the criteria to plain search() would emit "UID SEARCH UID <x>" — i.e.
        # a literal "UID" in the filters — which Gmail rejects with
        # "SEARCH command error: BAD Could not parse command".
        status, data = self._conn.uid("SEARCH", None, criteria)
        if status != "OK":
            raise EmailSourceError(
                f"IMAP search failed (status {status}).", retryable=True
            )
        raw = b" ".join(d for d in (data or []) if d)
        uids = [u.decode("ascii", "ignore") for u in raw.split() if u]
        return uids[-limit:]

    def _fetch_one(self, uid: str) -> Optional[bytes]:
        # UID FETCH addresses by UID (not sequence number), and BODY.PEEK[] is
        # mandatory: plain RFC822 would set \Seen.
        status, data = self._conn.uid("FETCH", uid, "(BODY.PEEK[])")
        if status != "OK":
            return None
        for item in data or []:
            if isinstance(item, tuple) and len(item) >= 2:
                return item[1]
        return None

    def _ingest(self, uid: str, raw: bytes) -> Optional[EmailMessage]:
        try:
            parsed = email.message_from_bytes(raw)
        except Exception as exc:
            logger.warning("Skipping unparseable IMAP message %s: %s", uid, exc)
            return None
        try:
            body, attachments, links = _body_from_message(parsed)
        except Exception as exc:
            logger.warning("Skipping unreadable IMAP message %s: %s", uid, exc)
            return None
        subject = _decode_header(parsed.get("Subject"))
        sender = _decode_header(parsed.get("From"))
        sender_name, addr = parseaddr(sender)
        message_id = _decode_header(parsed.get("Message-ID")).strip("<>")
        sent = _to_iso(parsed.get("Date"))
        return EmailMessage(
            message_id=message_id or f"imap-uid-{uid}",
            thread_id="",
            sender=sender,
            sender_name=_decode_header(sender_name) or addr,
            sender_email=(addr or "").lower(),
            subject=subject,
            # IMAP cannot expose Gmail's internalDate; both fields carry the
            # sender-written Date header so dedup still works on re-delivery.
            received_at=sent,
            sent_at=sent,
            snippet=re.sub(r"\s+", " ", body)[:200],
            body=body,
            labels=[],
            has_attachments=bool(attachments),
            attachment_names=attachments,
            links=links,
        )

    def fetch_new(self, max_results: Optional[int] = None) -> List[EmailMessage]:
        limit = int(max_results or DEFAULT_MAX_MESSAGES)
        self._connect()
        try:
            uids = self._uids_to_fetch(limit)
        except Exception:
            # A failed search usually means the session died; reconnect next
            # cycle rather than reusing a broken socket.
            self._invalidate()
            raise
        messages: List[EmailMessage] = []
        highest: Optional[int] = None
        try:
            for uid in uids:
                try:
                    raw = self._fetch_one(uid)
                except Exception as exc:
                    logger.warning("Failed to fetch IMAP message %s: %s", uid, exc)
                    continue
                if raw is None:
                    continue
                message = self._ingest(uid, raw)
                if message is None:
                    continue
                messages.append(message)
                if uid.isdigit():
                    value = int(uid)
                    highest = value if highest is None or value > highest else highest
        except EmailSourceError:
            self._invalidate()
            raise
        except Exception as exc:
            self._invalidate()
            raise EmailSourceError(
                f"IMAP sweep failed: {exc}", retryable=True
            ) from exc
        self.last_sweep = {
            "source": self.name,
            "uid_window": f"{uids[0] if uids else '-'}..{uids[-1] if uids else '-'}",
            "fetched": len(messages),
            "truncated": len(uids) >= limit,
        }
        if highest is not None:
            self._write_cursor(str(highest))
        return messages

    def health(self) -> dict:
        try:
            self._connect()
            self._close()
            return {
                "source": self.name,
                "ok": True,
                "detail": f"read-only session ok ({self.config.gmail_address})",
                "sweep": self.last_sweep,
            }
        except EmailSourceError as exc:
            return {"source": self.name, "ok": False, "detail": str(exc)}
        except Exception as exc:  # pragma: no cover - defensive
            return {"source": self.name, "ok": False, "detail": str(exc)}
