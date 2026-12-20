"""Email parsing, normalization, and deduplication.

Everything here treats message content as **untrusted data**. We extract
fields and hashes; we never interpret email text as instructions and we never
download or execute attachments.
"""

from __future__ import annotations

import base64
import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any, Dict, List, Optional, Tuple

from database import Database, EmailRecord

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

# Anchors are the one piece of HTML the plain-text projection must not lose:
# ``strip_html`` keeps the anchor's *text* and throws the ``href`` away, so the
# pairs are captured here, before stripping, for the phishing rules to inspect.
# What a link *says* and where it *goes* are frequently different, and the
# difference is the single most common phishing signal there is.
_ANCHOR_RE = re.compile(
    r"<a\b[^>]*?href\s*=\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s>]+))[^>]*>(.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
#: Untrusted HTML can contain arbitrarily many anchors; bound the work.
_MAX_LINKS = 50

# Parsing is defensive on purpose: Gmail payloads are untrusted input, so a
# single malformed message must never raise — it would otherwise abort the whole
# fetch cycle and (because the message stays unread) wedge the 24/7 loop.
_MAX_PART_DEPTH = 40


def _as_dict(value: Any) -> Dict[str, Any]:
    """Return ``value`` if it is a mapping, else an empty dict."""
    return value if isinstance(value, dict) else {}


def _as_text(value: Any) -> str:
    """Coerce an untrusted header/snippet value to text."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


@dataclass
class EmailMessage:
    """Normalized representation of an email, independent of the source."""

    message_id: str
    thread_id: str = ""
    sender: str = ""  # display name + address, e.g. "Alice <a@x.com>"
    sender_name: str = ""
    sender_email: str = ""
    subject: str = ""
    received_at: str = ""  # ISO-8601 UTC; Gmail-assigned (internalDate)
    sent_at: str = ""  # ISO-8601 UTC per the sender's Date header; unverified
    snippet: str = ""
    body: str = ""
    labels: List[str] = field(default_factory=list)
    has_attachments: bool = False
    attachment_names: List[str] = field(default_factory=list)
    #: ``(destination, displayed_text)`` for every HTML anchor, extracted
    #: before ``strip_html`` discards the ``href``. Untrusted data: inspected
    #: by the phishing rules only — never fetched, rendered, or obeyed.
    links: List[Tuple[str, str]] = field(default_factory=list)

    @property
    def link_targets(self) -> List[str]:
        """Where the message's HTML links actually point (destinations only)."""
        return [dest for dest, _ in self.links]

    @property
    def content_hash(self) -> str:
        """Stable hash used for second-line duplicate detection.

        The timestamp in the basis is the *sent* time (the sender's Date
        header) when known, not the arrival time: a message redelivered
        under a fresh id keeps its headers but gets a new internalDate, so
        basing the hash on arrival would kill this line of defence.
        """
        stamp = (self.sent_at or self.received_at)[:16]
        basis = f"{self.sender_email}|{self.subject}|{stamp}|{self.snippet}"
        return hashlib.sha256(basis.encode("utf-8", "ignore")).hexdigest()[:32]


def _b64decode(data: str, charset: str = "") -> str:
    """Decode a base64url body part, honouring the charset it declares.

    Gmail does not normalise bodies to UTF-8: it base64url-encodes the bytes in
    whatever charset the *sender* used. Decoding everything as UTF-8 turns any
    ISO-8859-1/Windows-1252 message into ``U+FFFD`` replacement characters,
    which then poisons the summary the user reads and the text the urgency and
    phishing rules match against.
    """
    if not data:
        return ""
    raw = b""
    try:
        padded = data + "=" * (-len(data) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception:
        return ""

    for encoding in _candidate_encodings(charset):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    # Nothing fit: keep the bytes that are valid and mark the rest, rather than
    # raising. Untrusted input must never abort a sweep.
    return raw.decode("utf-8", errors="replace")


#: Encodings to try when the declared one fails or is absent. cp1252 covers
#: Windows senders; latin-1 never fails and preserves byte-for-byte length.
_FALLBACK_ENCODINGS = ("utf-8", "windows-1252", "latin-1")


def _candidate_encodings(charset: str) -> List[str]:
    """The declared charset first, then the fallbacks, without duplicates."""
    declared = (charset or "").strip().strip('"').strip("'")
    # An untrusted charset name is a codec lookup, not an instruction: bound it
    # and let the LookupError in _b64decode discard anything unknown.
    if len(declared) > 64:
        declared = ""
    ordered = [declared] if declared else []
    ordered += [enc for enc in _FALLBACK_ENCODINGS if enc not in ordered]
    return ordered


_CHARSET_PARAM_RE = re.compile(
    r"charset\s*=\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s;]+))", re.IGNORECASE
)


def _charset_of(payload: Dict[str, Any]) -> str:
    """Read ``charset`` from a part's own ``Content-Type`` header, if any."""
    headers = payload.get("headers")
    if not isinstance(headers, list):
        return ""
    value = _header(headers, "Content-Type")
    if not value:
        return ""
    match = _CHARSET_PARAM_RE.search(value)
    if not match:
        return ""
    return (match.group(1) or match.group(2) or match.group(3) or "").strip()


def strip_html(text: str) -> str:
    """Very small HTML-to-text helper (no external deps).

    Safe by design: it only ever produces plain text for storage/summary.
    Rendering to a UI happens elsewhere with HTML escaping.

    Note what this deliberately drops: ``<a href="...">`` keeps the anchor's
    *text* and discards the destination. The caller extracts
    :func:`extract_anchors` before stripping so the destination is not lost.
    """
    if not text:
        return ""
    no_scripts = re.sub(
        r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text
    )
    text = _TAG_RE.sub(" ", no_scripts)
    text = html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def extract_anchors(html_text: str) -> List[Tuple[str, str]]:
    """Return ``(destination, displayed_text)`` for each anchor in ``html``.

    Untrusted input: results are data for the phishing rules to inspect. This
    never fetches a URL and never treats anchor text as markup. Bounded to
    ``_MAX_LINKS`` pairs so hostile, anchor-stuffed HTML cannot grow memory
    without limit.
    """
    if not html_text:
        return []
    # Anchor-looking markup inside script/style is code, not a link.
    scan_area = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html_text)
    anchors: List[Tuple[str, str]] = []
    for m in _ANCHOR_RE.finditer(scan_area):
        dest = html.unescape((m.group(1) or m.group(2) or m.group(3) or "").strip())
        # The displayed text is compared against the destination later, so it
        # must be plain text: strip any nested markup first.
        shown = strip_html(m.group(4) or "")
        if dest:
            anchors.append((dest, shown))
        if len(anchors) >= _MAX_LINKS:
            break
    return anchors


def _walk_parts(payload: Dict[str, Any], out: Dict[str, List[Any]], _depth: int = 0) -> None:
    """Collect text/plain, text/html bodies, attachment names and anchors.

    Tolerates arbitrary malformed shapes (non-dict body/parts, non-list parts,
    absurd nesting depth) and never raises.
    """
    if _depth > _MAX_PART_DEPTH or not isinstance(payload, dict):
        return
    mime = _as_text(payload.get("mimeType"))
    body = _as_dict(payload.get("body"))
    filename = _as_text(payload.get("filename"))
    part_id = body.get("attachmentId")
    if filename:
        out["attachments"].append(filename)
    data = body.get("data")
    # A charset is per-part, not per-message: multipart mail routinely mixes
    # UTF-8 and Windows-1252 parts in the same payload.
    charset = _charset_of(payload)
    if mime == "text/plain" and isinstance(data, str) and data:
        out["plain"].append(_b64decode(data, charset))
    elif mime == "text/html" and isinstance(data, str) and data:
        html_text = _b64decode(data, charset)
        out["html"].append(html_text)
        # Capture destinations *before* any caller strips the HTML: the
        # phishing detector must see where a link goes, not just what it says.
        out.setdefault("anchors", []).extend(extract_anchors(html_text))
    elif part_id and not filename:
        # Inline attachment with no name; ignore content (never auto-download).
        pass
    parts = payload.get("parts")
    if isinstance(parts, list):
        for child in parts:
            _walk_parts(child, out, _depth + 1)


def _header(headers: List[Dict[str, str]], name: str) -> str:
    if not isinstance(headers, list):
        return ""
    for h in headers:
        if not isinstance(h, dict):
            continue
        if _as_text(h.get("name")).lower() == name.lower():
            return _as_text(h.get("value"))
    return ""


def _header_iso(date_value: str) -> str:
    """Normalise a Date header to ISO-8601 UTC, or ``""`` if unusable."""
    if not date_value:
        return ""
    try:
        dt = parsedate_to_datetime(date_value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except Exception:
        return ""


def _to_iso(date_value: str, internal_date: Optional[str]) -> str:
    """Resolve the stored ``received_at`` from the two timestamp sources.

    Gmail's ``internalDate`` (the arrival time its servers assigned) wins:
    ``received_at`` drives ``ORDER BY received_at DESC`` on the dashboard, and
    the Date header is written by the sender, who can set it to any value - a
    spoofed future date would pin junk to the top of the dashboard forever.
    The header is the fallback when internalDate is missing or unparseable;
    the wall clock only when both fail, so the value is always a valid string.
    """
    if internal_date:
        try:
            secs = int(internal_date) / 1000.0
            return (
                datetime.fromtimestamp(secs, tz=timezone.utc)
                .replace(microsecond=0)
                .isoformat()
            )
        except Exception:
            pass
    header = _header_iso(date_value)
    if header:
        return header
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_gmail_message(raw: Dict[str, Any], *, include_body: bool = True) -> EmailMessage:
    """Convert a Gmail API ``messages.get`` payload into an EmailMessage.

    Total by contract: any shape of ``raw`` yields an EmailMessage rather than
    an exception, so untrusted/malformed mail cannot break the fetch loop.
    """
    if not isinstance(raw, dict):
        raw = {}
    payload = _as_dict(raw.get("payload"))
    headers = payload.get("headers")
    if not isinstance(headers, list):
        headers = []

    from_hdr = _header(headers, "From")
    try:
        name, addr = parseaddr(from_hdr)
    except Exception:  # pragma: no cover - parseaddr is already permissive
        name, addr = "", ""

    collected: Dict[str, List[Any]] = {
        "plain": [], "html": [], "attachments": [], "anchors": [],
    }
    _walk_parts(payload, collected)

    text = "\n".join(collected["plain"]).strip()
    if not text and collected["html"]:
        text = strip_html("\n".join(collected["html"]))

    body = text if include_body else ""
    snippet = _as_text(raw.get("snippet")) or strip_html(text)[:200]

    labels = raw.get("labelIds")
    if not isinstance(labels, list):
        labels = []

    date_hdr = _header(headers, "Date")
    return EmailMessage(
        message_id=_as_text(raw.get("id")),
        thread_id=_as_text(raw.get("threadId")),
        sender=from_hdr,
        sender_name=name or addr,
        sender_email=(addr or "").lower(),
        subject=_header(headers, "Subject"),
        received_at=_to_iso(date_hdr, raw.get("internalDate")),
        sent_at=_header_iso(date_hdr),
        snippet=_WS_RE.sub(" ", snippet).strip(),
        body=body,
        labels=[_as_text(label) for label in labels],
        has_attachments=bool(collected["attachments"]),
        attachment_names=collected["attachments"],
        links=collected.get("anchors", []),
    )


def build_sample_message(
    *,
    message_id: str,
    sender: str,
    subject: str,
    body: str,
    date: Optional[str] = None,
    labels: Optional[List[str]] = None,
) -> EmailMessage:
    """Convenience constructor used by mock data and tests."""
    name, addr = parseaddr(sender)
    return EmailMessage(
        message_id=message_id,
        thread_id=message_id,
        sender=sender,
        sender_name=name or addr,
        sender_email=addr.lower(),
        subject=subject,
        received_at=date or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        snippet=_WS_RE.sub(" ", body)[:200],
        body=body,
        labels=labels or ["UNREAD", "INBOX"],
    )


class EmailProcessor:
    """Parses and deduplicates messages before they reach the analyzer."""

    def __init__(self, db: Database):
        self.db = db

    def is_duplicate(self, message: EmailMessage) -> bool:
        if not message.message_id:
            return False
        if self.db.is_processed(message.message_id):
            return True
        # Second line of defence for the rare case of a re-delivered message
        # arriving under a fresh id.
        return self.db.is_duplicate_content(message.content_hash)

    def persist(self, message: EmailMessage, record: EmailRecord) -> None:
        self.db.save_email(record)

    def filter_new(self, messages: List[EmailMessage]) -> List[EmailMessage]:
        """Return only messages not seen before, preserving order."""
        fresh, seen = [], set()
        for msg in messages:
            if msg.message_id in seen:
                continue
            seen.add(msg.message_id)
            if not self.is_duplicate(msg):
                fresh.append(msg)
        return fresh
