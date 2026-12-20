"""Email retrieval sources.

Two implementations are provided:

* :class:`MockEmailSource` — reads fictional messages from ``mock_data.py``.
  Used for offline development and automated tests. No credentials, no network.
* :class:`GmailSource` — official Gmail API with OAuth 2.0, **read-only scope**.
  The heavy Google libraries are imported lazily so the rest of the project
  (and the test suite) works without them installed.

Security notes:
  * Only the ``gmail.readonly`` scope is requested.
  * The cached token's granted scopes are verified against the read-only policy
    (``token_scope_status`` / ``authorize_and_describe``) so a wider grant is
    caught instead of silently used.
  * The OAuth client secret file and the cached token are read from disk but
    never logged and never embedded in source.
  * Message bodies are only fetched when explicitly configured.
"""

from __future__ import annotations

import json
import logging
import time
from typing import List, Optional

from config import Config, GMAIL_READONLY_SCOPE
from email_processor import EmailMessage, parse_gmail_message
from secure_store import restrict_permissions

logger = logging.getLogger(__name__)

#: Initial-backlog Gmail query. Unread mail in the Primary tab, never chats.
#: Used only for the first sweep (or the first sweep after the cursor is lost)
#: so a brand-new agent does not replay the entire historical Primary tab.
DEFAULT_GMAIL_QUERY = "is:unread -in:chats category:primary"

#: Steady-state Gmail query. Read-only access never marks mail as read, but the
#: user may read a new message on another device before the next poll. Because
#: the incremental sweep is already bounded by ``after:<cursor>``, dropping
#: ``is:unread`` here means "newly received" is detected even when the user has
#: already opened the mail. Opt out with ``INCLUDE_READ_NEW=false``.
INCREMENTAL_GMAIL_QUERY = "-in:chats category:primary"

#: How far back an unread-only sweep rewinds the cursor below the instant it
#: ran. Read-only access hides mail the user has already opened, so such a sweep
#: cannot anchor on the newest message it found; it anchors on the moment it ran
#: instead, minus this margin. The margin absorbs modest clock skew between this
#: machine and Google, and only ever costs a bounded re-listing that exact dedup
#: makes free.
EMPTY_SWEEP_BACKDATE_MS = 5 * 60 * 1000

#: How many consecutive sweeps a message is allowed to fail before the agent
#: stops holding the cursor back for it. Refusing to advance the cursor is the
#: only safe answer to "I could not read this message" -- advancing would skip
#: it forever -- but one permanently broken message must not stop a 24/7 agent
#: from ever processing new mail again. After this many failed sweeps the cursor
#: is released and the message is given up on, loudly, rather than silently
#: looping on the same window forever.
MAX_CURSOR_STALL_SWEEPS = 3

#: The only scope the agent is allowed to hold. Requesting nothing else means
#: the agent physically cannot send, delete, label or modify mail.
REQUIRED_GMAIL_SCOPES = (GMAIL_READONLY_SCOPE,)

#: Full-mailbox access. Everything under this prefix is wider than read-only.
GMAIL_FULL_SCOPE = "https://mail.google.com/"
_GMAIL_SCOPE_PREFIX = "https://www.googleapis.com/auth/gmail."


class EmailSourceError(RuntimeError):
    """Raised for retrieval failures (network, auth, quota).

    ``retryable`` separates transient problems (network blips, rate limits,
    5xx responses) from permanent ones (missing/expired credentials) so the
    scheduler can back off sensibly instead of hammering the API.
    """

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        retry_after: Optional[float] = None,
    ):
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after


def classify_gmail_failure(status: Optional[int], reason: str = "") -> tuple:
    """Map an HTTP status/reason to ``(retryable, short_note)``.

    Pure function so the policy is unit-testable without the Google libs.
    """
    reason = (reason or "").lower()
    if status is None:
        return True, "network_error"
    if status == 401:
        return False, "auth_expired"
    if status == 403:
        if "ratelimit" in reason or "quota" in reason or "rate limit" in reason:
            return True, "rate_limited"
        return False, "forbidden"
    if status == 429:
        return True, "rate_limited"
    if 500 <= status < 600:
        return True, "server_error"
    return False, "http_error"


def is_privileged_mail_scope(scope: str) -> bool:
    """True if ``scope`` grants more Gmail power than read-only.

    The agent only ever asks for ``gmail.readonly``; a cached token that grants
    anything wider (full mailbox, modify, send, compose, labels, settings) is a
    least-privilege violation and is flagged rather than silently used.
    """
    if not isinstance(scope, str):
        return False
    if scope == GMAIL_FULL_SCOPE:
        return True
    return scope.startswith(_GMAIL_SCOPE_PREFIX) and scope != GMAIL_READONLY_SCOPE


def token_scope_status(
    token_data, required=REQUIRED_GMAIL_SCOPES
) -> dict:
    """Classify the scopes recorded in a cached OAuth token file.

    Pure and offline: ``token_data`` is the parsed ``token.json`` (a ``dict``)
    or ``None``. Google's ``Credentials`` object reports the *requested* scopes,
    not the granted ones, so the token file itself is the only honest record of
    what consent actually allowed.

    Returns ``{"known", "granted", "missing", "excess"}``:

    * ``known``   - the file recorded a usable ``scopes`` list
    * ``granted`` - every scope named in the file
    * ``missing`` - required scopes the token does not grant
    * ``excess``  - granted scopes wider than read-only (least-privilege
                    violation)
    """
    granted: List[str] = []
    known = False
    if isinstance(token_data, dict):
        raw = token_data.get("scopes")
        if isinstance(raw, (list, tuple)):
            granted = [s for s in raw if isinstance(s, str) and s]
            known = bool(granted)
        elif isinstance(raw, str) and raw.strip():
            granted = raw.split()
            known = True
    required = [s for s in required if s]
    if not known:
        return {"known": False, "granted": [], "missing": [], "excess": []}
    return {
        "known": True,
        "granted": granted,
        "missing": [s for s in required if s not in granted],
        "excess": [s for s in granted if is_privileged_mail_scope(s)],
    }


def _http_status(exc: Exception) -> Optional[int]:
    resp = getattr(exc, "resp", None)
    status = getattr(resp, "status", None)
    if status is None:
        status = getattr(exc, "status_code", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _retry_after(exc: Exception) -> Optional[float]:
    resp = getattr(exc, "resp", None)
    try:
        header = resp.get("retry-after") if resp is not None else None
    except Exception:
        header = None
    if not header:
        return None
    try:
        return float(header)
    except (TypeError, ValueError):
        return None


def _reason(exc: Exception) -> str:
    resp = getattr(exc, "resp", None)
    reason = getattr(resp, "reason", "") or ""
    return f"{reason} {exc}"


def _internal_ms(raw) -> Optional[int]:
    """Gmail's own receive time (ms). Total: any shape returns ``None``."""
    try:
        return int(raw.get("internalDate"))
    except (AttributeError, TypeError, ValueError):
        return None


class EmailSource:
    """Base interface for anything that can supply new emails."""

    name = "base"

    def fetch_new(self, max_results: Optional[int] = None) -> List[EmailMessage]:
        raise NotImplementedError

    def set_cursor_store(self, get, set) -> None:
        """Optional hook for a persistent high-water mark.

        Sources that can resume incrementally (Gmail) override this so the
        scheduler can hand them a place to remember how far they have read.
        Sources that always replay their whole input just ignore it, which
        keeps the scheduler free of source-specific branching.
        """
        return None

    def health(self) -> dict:
        return {"source": self.name, "ok": True, "detail": "ready"}


class MockEmailSource(EmailSource):
    """Offline source backed by static fictional data."""

    name = "mock"

    def __init__(self, messages: Optional[List[EmailMessage]] = None):
        if messages is None:
            from mock_data import mock_messages

            messages = mock_messages()
        self._messages = list(messages)
        self._cursor = 0

    def fetch_new(self, max_results: Optional[int] = None) -> List[EmailMessage]:
        """Return the next slice; ``None`` means "everything that is left"."""
        stop = self._cursor + int(max_results or len(self._messages))
        batch = self._messages[self._cursor : stop]
        self._cursor += len(batch)
        return batch

    def health(self) -> dict:
        return {
            "source": self.name,
            "ok": True,
            "detail": f"{len(self._messages) - self._cursor} mock message(s) left",
        }


class GmailSource(EmailSource):
    """Live Gmail via the official API (read-only)."""

    name = "gmail"

    def __init__(self, config: Config):
        self.config = config
        self._service = None
        self._creds = None
        # Optional persistent high-water mark, wired by the scheduler.
        self._cursor_get = None
        self._cursor_set = None
        #: Summary of the most recent sweep, surfaced through :meth:`health`.
        self.last_sweep: Optional[dict] = None
        #: Consecutive sweeps that had to hold the cursor back (see
        #: :data:`MAX_CURSOR_STALL_SWEEPS`). Reset as soon as a sweep is clean.
        self._stalled_sweeps: int = 0

    def set_cursor_store(self, get, set) -> None:
        """Persist how far we have read so each poll only sees new mail."""
        self._cursor_get = get
        self._cursor_set = set

    # ------------------------------------------------------------------ #
    # Cursor (milliseconds since the epoch, as Gmail's ``internalDate``)
    # ------------------------------------------------------------------ #
    def _read_cursor(self) -> Optional[int]:
        if not self._cursor_get:
            return None
        try:
            value = self._cursor_get()
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Could not read the mail cursor: %s", exc)
            return None
        try:
            ms = int(value)
        except (TypeError, ValueError):
            return None
        return ms if ms > 0 else None

    def _write_cursor(self, ms: Optional[int]) -> None:
        if not self._cursor_set or not ms:
            return
        try:
            self._cursor_set(int(ms))
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Could not persist the mail cursor: %s", exc)

    # ------------------------------------------------------------------ #
    # Authentication
    # ------------------------------------------------------------------ #
    def _authenticate(self):
        """Run/refresh the OAuth 2.0 flow, prompting once if needed.

        Requires the OAuth *desktop app* client file (credentials.json).
        The token is cached in ``GMAIL_TOKEN_FILE`` for subsequent runs.

        Every failure is surfaced as an :class:`EmailSourceError` so the caller
        applies health/backoff policy instead of crashing the monitoring loop.
        """
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
        except ImportError as exc:  # pragma: no cover - depends on env
            raise EmailSourceError(
                "Google client libraries are not installed. Run "
                "`pip install -r requirements.txt` (or use the mock source).",
                retryable=False,
            ) from exc

        creds = None
        token_path = self.config.gmail_token_file
        if token_path.exists():
            try:
                creds = Credentials.from_authorized_user_file(
                    str(token_path), self.config.gmail_scopes
                )
            except Exception as exc:
                # Corrupt/half-written token: discard it and re-authorise below.
                logger.warning(
                    "Ignoring unreadable cached token %s (%s).", token_path, exc
                )
                creds = None
        if (
            creds
            and getattr(creds, "expired", False)
            and getattr(creds, "refresh_token", None)
        ):
            try:
                creds.refresh(Request())
            except Exception as exc:  # token revoked / no network
                logger.warning("Token refresh failed (%s); re-authorising.", exc)
                creds = None
        if not creds or not getattr(creds, "valid", False):
            if not self.config.gmail_credentials_file.exists():
                raise EmailSourceError(
                    f"OAuth client file not found: "
                    f"{self.config.gmail_credentials_file}. See README section 5.",
                    retryable=False,
                )
            try:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.config.gmail_credentials_file), self.config.gmail_scopes
                )
                creds = flow.run_local_server(port=0)
            except Exception as exc:
                raise EmailSourceError(
                    f"OAuth consent failed ({exc}). Delete {token_path.name} and "
                    f"finish the browser consent, then retry.",
                    retryable=False,
                ) from exc
            try:  # caching the token is best-effort, never fatal
                token_path.parent.mkdir(parents=True, exist_ok=True)
                token_path.write_text(creds.to_json(), encoding="utf-8")
                restrict_permissions(token_path)
                logger.info("Saved OAuth token to %s", token_path)
            except Exception as exc:
                logger.warning("Could not cache the OAuth token: %s", exc)

        self._creds = creds
        self._warn_if_over_scoped()

        try:
            from googleapiclient.discovery import build

            self._service = build(
                "gmail", "v1", credentials=creds, cache_discovery=False
            )
        except Exception as exc:
            raise EmailSourceError(
                f"Could not initialise the Gmail client: {exc}",
                retryable=True,
            ) from exc
        return self._service

    def _get_service(self):
        if self._service is None:
            self._authenticate()
        return self._service

    # ------------------------------------------------------------------ #
    # Scope verification (least privilege)
    # ------------------------------------------------------------------ #
    def token_scopes(self) -> tuple:
        """Granted scopes recorded in the cached token. ``(scopes, known)``.

        Reads the token file rather than ``Credentials.scopes`` because google-auth
        echoes the *requested* scopes back on the object, which would always look
        read-only even if consent granted more.
        """
        path = self.config.gmail_token_file
        if not path.exists():
            return [], False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Could not read %s to verify scopes: %s", path.name, exc)
            return [], False
        if not isinstance(data, dict) or not isinstance(
            data.get("scopes"), (list, tuple)
        ):
            return [], False
        return [s for s in data["scopes"] if isinstance(s, str) and s], True

    def scope_status(self) -> dict:
        """Least-privilege report for the cached token (pure, no network)."""
        scopes, known = self.token_scopes()
        return token_scope_status({"scopes": scopes} if known else None)

    def _warn_if_over_scoped(self) -> None:
        status = self.scope_status()
        if status["excess"]:
            logger.warning(
                "Cached OAuth token grants more than read-only (%s). The agent "
                "only uses gmail.readonly; delete %s and run "
                "`python scheduler.py --authorize` to restore least privilege.",
                ", ".join(status["excess"]),
                self.config.gmail_token_file.name,
            )

    def authorize_and_describe(self) -> dict:
        """Run/verify consent once and report the account and granted scopes.

        Offline-callable through a stubbed ``_authenticate`` so the consent
        verification is testable without a browser or the network.
        """
        service = self._authenticate()
        account = None
        try:
            profile = (
                service.users()
                .getProfile(userId=self.config.gmail_user_id)
                .execute()
            )
            account = profile.get("emailAddress") if isinstance(profile, dict) else None
        except Exception as exc:  # consent succeeded; the profile read is a nicety
            logger.warning("Could not read the Gmail profile after consent: %s", exc)
        scopes, known = self.token_scopes()
        return {
            "account": account,
            "scopes": scopes,
            "scopes_known": known,
            "token_file": str(self.config.gmail_token_file),
            "scope_status": token_scope_status(
                {"scopes": scopes} if known else None
            ),
        }

    # ------------------------------------------------------------------ #
    # Retrieval
    # ------------------------------------------------------------------ #
    def _list_refs(self, query: str, limit: int) -> tuple:
        """List message references, following ``nextPageToken``.

        Gmail returns newest-first, so page one always holds the mail the user
        cares about most. Returns ``(refs, truncated, pages)``; ``truncated``
        means the sweep limit stopped us before the mailbox was exhausted, so
        the caller can warn instead of silently ignoring older unread mail.
        """
        service = self._get_service()
        limit = max(1, int(limit))
        page_size = max(1, min(int(self.config.gmail_page_size), 500))
        refs: List[dict] = []
        pages = 0
        token = None
        truncated = False

        while True:
            kwargs = {
                "userId": self.config.gmail_user_id,
                "q": query,
                "maxResults": max(1, min(page_size, limit - len(refs))),
            }
            if token:
                kwargs["pageToken"] = token
            try:
                listing = service.users().messages().list(**kwargs).execute()
            except Exception as exc:  # HttpError, transport errors, etc.
                retryable, note = classify_gmail_failure(
                    _http_status(exc), _reason(exc)
                )
                # A non-retryable failure (revoked token) always needs attention,
                # and a failed *first* page means nothing was listed at all.
                if pages == 0 or not retryable:
                    raise EmailSourceError(
                        f"Gmail list failed ({note}): {exc}",
                        retryable=retryable,
                        retry_after=_retry_after(exc),
                    ) from exc
                # A later page failed transiently. Keep what we already listed so
                # the new mail in it is still delivered; the rest retries later.
                logger.warning(
                    "Gmail list page %s failed (%s): %s", pages + 1, note, exc
                )
                truncated = True
                break

            pages += 1
            refs.extend(
                ref for ref in (listing.get("messages") or []) if isinstance(ref, dict)
            )
            token = listing.get("nextPageToken")
            if len(refs) >= limit:
                truncated = bool(token)
                break
            if not token:
                break

        return refs[:limit], truncated, pages

    def _fetch_message(self, service, ref_id: str):
        """Fetch one raw message. ``None`` means "skip, retryable failure"."""
        try:
            return (
                service.users()
                .messages()
                .get(
                    userId=self.config.gmail_user_id,
                    id=ref_id,
                    format="full",
                )
                .execute()
            )
        except Exception as exc:
            retryable, note = classify_gmail_failure(_http_status(exc), _reason(exc))
            if not retryable:
                # e.g. the token was revoked mid-run: needs attention now.
                raise EmailSourceError(
                    f"Gmail message fetch failed ({note}): {exc}",
                    retryable=False,
                    retry_after=_retry_after(exc),
                ) from exc
            logger.warning("Failed to fetch message %s (%s): %s", ref_id, note, exc)
            return None

    def fetch_new(
        self,
        max_results: Optional[int] = None,
        query: Optional[str] = None,
    ) -> List[EmailMessage]:
        """Fetch new mail, resuming from the persisted cursor when present.

        Steady state: only mail newer than the last successful sweep is listed
        (``after:``), so a poll is one cheap list call instead of re-reading the
        whole unread set. The initial sweep (and any first run after the cursor
        is lost) covers the current *unread* backlog up to
        ``GMAIL_BACKLOG_LIMIT``.

        Once a cursor exists the unread filter is dropped (unless
        ``INCLUDE_READ_NEW=false``) so mail the user read on another device
        between polls is still treated as newly received. Deduplication is
        exact, so re-listing the overlap second costs nothing. Pass ``query``
        explicitly to override this choice entirely.
        """
        limit = int(max_results or self.config.gmail_backlog_limit)
        # Captured before listing: anything that arrives from here on has a
        # higher internalDate and is therefore still after the cursor next poll.
        started_at_ms = int(time.time() * 1000)
        cursor = self._read_cursor()
        base_query = query
        if base_query is None:
            incremental = bool(cursor) and self.config.gmail_include_read_new
            base_query = (
                INCREMENTAL_GMAIL_QUERY if incremental else DEFAULT_GMAIL_QUERY
            )
        effective_query = base_query
        if cursor:
            # ``after:`` has second precision: overlap by a second so mail that
            # shares a second with the cursor is never missed. Duplicate
            # processing is impossible because dedup is exact.
            effective_query = f"{base_query} after:{max(0, cursor // 1000 - 1)}"

        refs, truncated, pages = self._list_refs(effective_query, limit)
        #: True while the sweep could only see unread mail (see the cursor rule).
        unread_only = "is:unread" in base_query

        service = self._get_service()
        messages: List[EmailMessage] = []
        unreachable = 0
        #: Gmail receive time per message, used for arrival ordering. The Date
        #: header is sender-controlled and cannot be trusted for ordering.
        order: dict = {}
        newest_ms: Optional[int] = None

        def ingest(raw, ref_id: str):
            """Record one successfully fetched message. ``None`` = unusable."""
            nonlocal newest_ms
            ms = _internal_ms(raw)
            if ms is not None:
                newest_ms = ms if newest_ms is None else max(newest_ms, ms)
            try:
                message = parse_gmail_message(
                    raw, include_body=self.config.store_email_body
                )
            except Exception as exc:
                # Untrusted/malformed payload: skip it, never abort the batch.
                logger.warning("Skipping unparseable message %s: %s", ref_id, exc)
                return None
            if not message.message_id:
                logger.warning("Skipping message with no id: %s", ref_id)
                return None
            if ms is not None:
                order[message.message_id] = ms
            return message

        #: Ids whose GET failed with a *transient* error. They are not lost:
        #: they are the reason the cursor refuses to move past them below.
        failed_ids: List[str] = []
        for ref in refs:
            ref_id = ref.get("id") if isinstance(ref, dict) else None
            if not ref_id:
                logger.warning("Skipping message reference without an id: %r", ref)
                continue
            raw = self._fetch_message(service=service, ref_id=ref_id)
            if raw is None:
                unreachable += 1
                failed_ids.append(ref_id)
                continue
            message = ingest(raw, ref_id)
            if message is not None:
                messages.append(message)

        if refs and not messages and unreachable == len(refs):
            raise EmailSourceError(
                f"All {len(refs)} message fetches failed", retryable=True
            )

        # One retry pass for the transient failures before concluding the sweep.
        # A 429/5xx usually clears in well under a second, and re-listing the
        # whole window on the next poll costs far more quota than re-GETting a
        # handful of ids.
        for ref_id in list(failed_ids):
            raw = self._fetch_message(service=service, ref_id=ref_id)
            if raw is None:
                continue
            failed_ids.remove(ref_id)
            unreachable -= 1
            message = ingest(raw, ref_id)
            if message is not None:
                messages.append(message)

        # Advance the high-water mark. When the sweep was truncated the
        # remainder is untouched and either stays unread or is newer than the
        # cursor we did not move, so it is re-listed on the next poll.
        #
        # The same is true of a message we could not fetch: moving the cursor
        # past it would skip it forever, because read-only access cannot mark
        # anything unread again. Dedup is exact, so re-listing the window is
        # free; only the unfetched message is actually re-processed.
        hold = False
        if not truncated:
            if failed_ids:
                self._stalled_sweeps += 1
                hold = self._stalled_sweeps <= MAX_CURSOR_STALL_SWEEPS
            else:
                self._stalled_sweeps = 0

        if not truncated and not hold:
            #: An unread-only sweep cannot prove it saw everything older than the
            #: newest message it happened to find, because read-only access hides
            #: mail the user already opened. Anchoring on that newest message
            #: would leave the gap between it and "now" permanently uncrossable —
            #: exactly where read-between-polls mail hides. Anchoring on the
            #: instant the sweep ran instead is both safe (unread mail older than
            #: that was listed and processed) and complete (anything newer lands
            #: after the cursor and is caught next poll, read state or not).
            anchor = newest_ms if not unread_only else None
            self._write_cursor(anchor if anchor is not None
                               else started_at_ms - EMPTY_SWEEP_BACKDATE_MS)

        self.last_sweep = {
            "listed": len(refs),
            "fetched": len(messages),
            "pages": pages,
            "limit": limit,
            "truncated": truncated,
            "incremental": bool(cursor),
            # Honest about what this poll could see: unread-only for a backlog
            # sweep, all newly received mail once the cursor exists.
            "unread_only": unread_only,
            "unreachable": unreachable,
            "failed_ids": list(failed_ids),
            "cursor_held": hold,
            "stalled_sweeps": self._stalled_sweeps,
        }
        if truncated:
            logger.warning(
                "Sweep truncated at GMAIL_BACKLOG_LIMIT=%s (%s listed). "
                "Raise GMAIL_BACKLOG_LIMIT to sweep the rest.",
                limit,
                len(refs),
            )
        if hold:
            logger.warning(
                "Cursor held: %s message(s) could not be fetched (%s). "
                "They are retried on the next poll; the cursor moves only "
                "once every listed message has actually been read.",
                len(failed_ids),
                ", ".join(failed_ids[:5]),
            )
        elif failed_ids:
            logger.error(
                "Giving up on %s message(s) after %s consecutive failed "
                "sweeps (%s). Releasing the cursor so a permanently broken "
                "message cannot stop a 24/7 agent from seeing new mail.",
                len(failed_ids),
                self._stalled_sweeps,
                ", ".join(failed_ids[:5]),
            )
        elif messages:
            logger.debug("Sweep: %s", self.last_sweep)

        # Oldest first, by Gmail's own receive time: arrival order is the natural
        # order for digests and for the dashboard's "latest" list.
        messages.sort(key=lambda m: (order.get(m.message_id, 0), m.received_at or ""))
        return messages

    def health(self) -> dict:
        note = ""
        if self.last_sweep:
            sweep = self.last_sweep
            note = f"last sweep {sweep['fetched']}/{sweep['listed']} fetched"
            if sweep.get("truncated"):
                note += f" (truncated at GMAIL_BACKLOG_LIMIT={sweep.get('limit')})"
            if sweep.get("cursor_held"):
                note += (
                    f"; CURSOR HELD - {sweep.get('unreachable', 0)} message(s) "
                    "could not be fetched and will be retried next poll"
                )
        try:
            service = self._get_service()
            profile = service.users().getProfile(
                userId=self.config.gmail_user_id
            ).execute()
            detail = f"authed as {profile.get('emailAddress', 'unknown')}"
            return {
                "source": self.name,
                "ok": True,
                "detail": f"{detail}; {note}" if note else detail,
                "sweep": self.last_sweep,
            }
        except Exception as exc:
            return {
                "source": self.name,
                "ok": False,
                "detail": str(exc),
                "sweep": self.last_sweep,
            }


def build_source(config: Config, *, force_mock: bool = False) -> EmailSource:
    """Factory: pick the mock source unless live access is explicitly wanted."""
    if force_mock or config.use_mock_source:
        logger.info("Using MockEmailSource (offline).")
        return MockEmailSource()
    if config.gmail_imap_enabled:
        from imap_client import ImapSource

        logger.info("Using ImapSource (live, read-only IMAP for %s).",
                    config.gmail_address)
        return ImapSource(config)
    logger.info("Using GmailSource (live, scope=%s).", GMAIL_READONLY_SCOPE)
    return GmailSource(config)


def authorize_gmail(config: Config, *, out=print) -> int:
    """Complete or verify the Gmail OAuth consent, then stop. Never monitors.

    The isolated, verifiable consent step (``python scheduler.py --authorize``):
    it opens the browser once, caches ``token.json``, and then proves *which
    account* was authorised and *which scopes* were granted, so a least-privilege
    violation is caught **before** any monitoring is allowed to start.

    Returns 0 only when a usable read-only token is cached.
    """
    source = GmailSource(config)
    out("Requesting Gmail read-only access (a browser window may open once)...")
    try:
        report = source.authorize_and_describe()
    except EmailSourceError as exc:
        out(f"[FAIL] {exc}")
        if getattr(exc, "retryable", True):
            out("       This looks transient - check your connection and retry.")
        else:
            out("       Fix: see README section 5 (Gmail setup).")
        return 1
    except Exception as exc:  # unexpected: never dump a traceback at the user
        logger.exception("Unexpected authorization error")
        out(f"[FAIL] Unexpected authorization error: {exc}")
        return 1

    scopes = report.get("scope_status") or {}
    out(f"[OK]   Authorized account: {report.get('account') or 'unknown'}")
    out(f"       Token cached at   : {report.get('token_file')}")
    if not report.get("scopes_known"):
        out(
            "[INFO] The token does not record its scopes, so least privilege "
            "cannot be verified. Re-run after deleting token.json if unsure."
        )
        return 0
    out(f"       Granted scopes    : {', '.join(scopes.get('granted', []))}")
    if scopes.get("missing"):
        out(
            "[WARN] The token does not grant gmail.readonly: "
            f"{', '.join(scopes['missing'])}"
        )
        out("       Delete token.json and re-run: python scheduler.py --authorize")
        return 1
    if scopes.get("excess"):
        out("[WARN] Least-privilege violation - consent granted wider access:")
        for scope in scopes["excess"]:
            out(f"         - {scope}")
        out("       Delete token.json and re-run: python scheduler.py --authorize")
        return 1
    out("[OK]   Read-only confirmed: no send/modify/delete scope was granted.")
    return 0
