"""Notification delivery: Windows desktop, console, and optional Telegram.

Responsibilities:
  * decide whether a given email warrants an immediate alert,
  * honour quiet hours and priority thresholds,
  * guarantee that a burst of mail cannot become a burst of alerts: each cycle
    has an immediate-alert budget and the overflow is digested, never dropped,
  * batch routine mail into a digest that survives a restart (its message ids
    are persisted, so a reboot cannot silently lose queued mail),
  * guarantee no duplicate alerts for the same email,
  * record every attempt in the notification history.

Channels are pluggable and degrade gracefully: if an optional dependency is
missing, the agent keeps running and reports the limitation honestly instead
of crashing.
"""

from __future__ import annotations

import html
import json
import logging
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from config import Config, priority_at_least
from database import Database
from email_processor import EmailMessage
from ai_analyzer import AnalysisResult

logger = logging.getLogger(__name__)

# CallMeBot free WhatsApp relay endpoint (unofficial third-party service).
CALLMEBOT_WHATSAPP_URL = "https://api.callmebot.com/whatsapp.php"

# SQLite state key remembering which calendar day the digest was last sent.
LAST_DIGEST_DATE = "last_digest_date"

# SQLite state key holding the message ids still waiting in the digest queue.
# Only ids are stored, never content: encrypted databases must not acquire a
# plaintext copy of subjects in the state table.
DIGEST_QUEUE_STATE = "digest_queue_ids"

#: Bound the persisted queue so the state row cannot grow without limit.
DIGEST_QUEUE_MAX = 500


@dataclass(frozen=True)
class DigestItem:
    """One email waiting to be reported in a batch.

    Carries only what the batch text needs, so the queue can be rebuilt from
    the (possibly encrypted) ``processed_emails`` table after a restart.
    """

    message_id: str
    sender: str
    subject: str
    category: str


class NotificationChannel(ABC):
    """A destination that can display/send a single notification."""

    name = "base"

    @abstractmethod
    def send(self, title: str, body: str, priority: str) -> bool:
        ...

    def available(self) -> Tuple[bool, str]:
        return True, "ready"


class ConsoleChannel(NotificationChannel):
    """Always-available fallback channel (useful for servers/CI)."""

    name = "console"

    def send(self, title: str, body: str, priority: str) -> bool:
        text = f"[NOTIFY:{priority.upper()}] {title}\n{body}"
        stream = sys.stdout
        # Windows consoles often use cp1252, which cannot encode characters
        # such as the warning sign used in phishing alerts. Never let text
        # encoding break a notification.
        encoding = getattr(stream, "encoding", None) or "ascii"
        try:
            text.encode(encoding)
        except (UnicodeEncodeError, LookupError):
            text = text.encode(encoding, "replace").decode(encoding, "replace")
        print(text, file=stream, flush=True)
        return True


# Windows toast fields are fixed-size (NOTIFYICONDATAW): ``szInfoTitle`` is 64
# chars and ``szInfo`` is 256. plyer runs the balloon in a background thread, so
# exceeding either limit raises *inside that thread* and the alert is silently
# dropped - so we bound the text before handing it to the backend.
TOAST_TITLE_LIMIT = 63
TOAST_BODY_LIMIT = 255


def _toast_text(text: str, limit: int) -> str:
    """Collapse whitespace and truncate to a toast field's safe length."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 3].rstrip() + "..."


# --------------------------------------------------------------------------- #
# Outbound text limits
# --------------------------------------------------------------------------- #
# The Telegram Bot API rejects text longer than 4096 characters with HTTP 400,
# which would silently lose the alert. Alerts are short, but a digest of many
# emails can approach the limit, so bound it explicitly.
TELEGRAM_TEXT_LIMIT = 4096
# CallMeBot delivers the text inside a GET query string, so keep it well under
# common URL-length limits.
WHATSAPP_TEXT_LIMIT = 1500

# Matches a truncated HTML character entity at the end of a string, e.g. "&am".
_PARTIAL_ENTITY_RE = re.compile(r"&[A-Za-z#0-9]*$")


def _clip_raw(text: str, limit: int) -> str:
    """Truncate an already-readably-formatted string to ``limit`` characters."""
    flat = str(text if text is not None else "")
    if len(flat) <= limit:
        return flat
    return flat[: limit - 3].rstrip() + "..."


def _clip_html(escaped: str, limit: int) -> str:
    """Truncate escaped text without leaving a half-written entity behind.

    Cutting ``&amp;`` in the middle produces ``&am``, which Telegram rejects as
    malformed HTML (HTTP 400) - i.e. another silently lost alert. So a trailing
    partial entity is removed before the ellipsis is appended.
    """
    if len(escaped) <= limit:
        return escaped
    cut = _PARTIAL_ENTITY_RE.sub("", escaped[: limit - 3])
    return cut.rstrip() + "..."


class WindowsDesktopChannel(NotificationChannel):
    """Windows toast notification via win10toast (preferred) or plyer."""

    name = "desktop"

    def __init__(self, duration: int = 10):
        self.duration = duration
        self._backend = None
        self._status = "ready"
        # Prefer plyer: it is reliable on 64-bit Python. win10toast is a
        # fallback (it can fail on 64-bit with a WNDPROC/LRESULT error and
        # needs pkg_resources from setuptools<81).
        try:
            from plyer import notification  # type: ignore

            self._notifier = notification
            self._backend = "plyer"
        except Exception:
            try:
                from win10toast import ToastNotifier  # type: ignore

                self._notifier = ToastNotifier()
                self._backend = "win10toast"
            except Exception as exc:  # pragma: no cover - depends on host
                self._notifier = None
                self._status = f"unavailable ({exc.__class__.__name__})"

    def available(self) -> Tuple[bool, str]:
        # Always "available": when no toast backend exists we degrade to the
        # console/log channel rather than silently dropping the alert.
        if self._notifier is None:
            return True, f"degraded to console ({self._status})"
        return True, f"backend={self._backend}"

    def send(self, title: str, body: str, priority: str) -> bool:
        if self._notifier is None:
            return ConsoleChannel().send(title, body, priority)
        safe_title = _toast_text(title, TOAST_TITLE_LIMIT)
        safe_body = _toast_text(body, TOAST_BODY_LIMIT)
        try:
            if self._backend == "win10toast":
                self._notifier.show_toast(
                    safe_title, safe_body, duration=self.duration, threaded=True
                )
            else:
                self._notifier.notify(
                    title=safe_title, message=safe_body, timeout=10
                )
            return True
        except Exception as exc:  # pragma: no cover - depends on host
            logger.warning("Desktop notification failed: %s", exc)
            return ConsoleChannel().send(safe_title, safe_body, priority)


class TelegramChannel(NotificationChannel):
    """Optional Telegram bot channel. Requires explicit configuration.

    Message text is rendered with ``parse_mode=HTML`` and **escaped**, because
    email content is untrusted. Without escaping, a crafted subject or summary
    could inject a Telegram link (``<a href=...>``) and an unbalanced ``<`` or
    ``&`` would make Telegram reject the whole message with HTTP 400, silently
    losing the alert.
    """

    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str, timeout: int = 10):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.timeout = timeout

    def available(self) -> Tuple[bool, str]:
        if not self.bot_token or not self.chat_id:
            return False, "missing TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID"
        return True, "ready"

    @staticmethod
    def format_text(title: str, body: str) -> str:
        """Build the message, HTML-escaping the untrusted parts.

        Only ``&``, ``<`` and ``>`` need escaping for HTML mode (Telegram's
        supported tags are ``<b> <i> <a> <code> <pre>``), which makes any email
        text inert while keeping our own ``<b>`` title formatting.
        """
        safe_title = html.escape(_clip_raw(title, 200), quote=False)
        safe_body = html.escape(_clip_raw(body, TELEGRAM_TEXT_LIMIT), quote=False)
        return _clip_html(f"<b>{safe_title}</b>\n{safe_body}", TELEGRAM_TEXT_LIMIT)

    def send(self, title: str, body: str, priority: str) -> bool:
        text = self.format_text(title, body)
        data = urllib.parse.urlencode(
            {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": "true",
            }
        ).encode("utf-8")
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            req = urllib.request.Request(url, data=data, method="POST")
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if not 200 <= resp.status < 300:
                    logger.warning("Telegram send failed (HTTP %s)", resp.status)
                    return False
                payload = resp.read().decode("utf-8", "replace")
            # Telegram can answer 200 with {"ok": false, "description": ...}.
            try:
                parsed = json.loads(payload)
            except json.JSONDecodeError:
                return True
            if isinstance(parsed, dict) and parsed.get("ok") is False:
                logger.warning(
                    "Telegram rejected the message: %s",
                    parsed.get("description") or payload[:120],
                )
                return False
            return True
        except urllib.error.HTTPError as exc:  # subclass of URLError: check first
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:200]
            except Exception:  # pragma: no cover - defensive
                pass
            logger.warning(
                "Telegram rejected the message (HTTP %s): %s",
                exc.code,
                detail or exc,
            )
            return False
        except (urllib.error.URLError, OSError) as exc:
            logger.warning("Telegram send failed: %s", exc)
            return False


class WhatsAppChannel(NotificationChannel):
    """Optional WhatsApp channel via the free CallMeBot relay.

    This is an *unofficial* relay: message text (sender, subject, summary) is
    sent to CallMeBot, which forwards it to your WhatsApp number. It is
    opt-in, requires a key you obtain yourself, and is documented as such.
    """

    name = "whatsapp"

    def __init__(self, phone: str, api_key: str, timeout: int = 15):
        self.phone = phone
        self.api_key = api_key
        self.timeout = timeout

    def available(self) -> Tuple[bool, str]:
        if not self.phone or not self.api_key:
            return False, "missing WHATSAPP_PHONE / WHATSAPP_APIKEY"
        return True, "ready"

    def send(self, title: str, body: str, priority: str) -> bool:
        # Bound the text: CallMeBot carries it in a GET query string, and an
        # over-long URL is rejected by the relay.
        text = _clip_raw(f"*{title}*\n{body}", WHATSAPP_TEXT_LIMIT)
        query = urllib.parse.urlencode(
            {"phone": self.phone, "text": text, "apikey": self.api_key}
        )
        url = f"{CALLMEBOT_WHATSAPP_URL}?{query}"
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = resp.read().decode("utf-8", "replace").lower()
                ok = 200 <= resp.status < 300
                if ok and any(
                    marker in payload
                    for marker in ("error", "not allowed", "invalid", "limit")
                ):
                    logger.warning("CallMeBot rejected the message: %s", payload[:120])
                    ok = False
                return ok
        except (urllib.error.URLError, OSError) as exc:
            logger.warning("WhatsApp (CallMeBot) send failed: %s", exc)
            return False


class NotificationService:
    """Chooses channels, applies policy, and records history."""

    def __init__(self, config: Config, db: Database, channels: Optional[List[NotificationChannel]] = None):
        self.config = config
        self.db = db
        self.channels = channels if channels is not None else self._default_channels()
        self._digest_queue: List[DigestItem] = []

    # ------------------------------------------------------------------ #
    def _default_channels(self) -> List[NotificationChannel]:
        chans: List[NotificationChannel] = []
        if self.config.enable_desktop_notifications:
            chans.append(WindowsDesktopChannel())
        if self.config.enable_telegram:
            chans.append(
                TelegramChannel(
                    self.config.telegram_bot_token, self.config.telegram_chat_id
                )
            )
        if self.config.enable_whatsapp:
            chans.append(
                WhatsAppChannel(
                    self.config.whatsapp_phone, self.config.whatsapp_apikey
                )
            )
        if not chans:
            chans.append(ConsoleChannel())
        return chans

    def channel_status(self) -> List[Dict[str, object]]:
        out = []
        for ch in self.channels:
            ok, detail = ch.available()
            out.append({"channel": ch.name, "available": ok, "detail": detail})
        return out

    # ------------------------------------------------------------------ #
    # Policy
    # ------------------------------------------------------------------ #
    def in_quiet_hours(self, now: Optional[datetime] = None) -> bool:
        now = now or datetime.now()
        minutes = now.hour * 60 + now.minute
        start, end = self.config.quiet_hours_span()
        if start == end:
            return False
        if start < end:
            return start <= minutes < end
        return minutes >= start or minutes < end  # wraps midnight

    def should_alert(self, priority: str) -> bool:
        return priority_at_least(priority, self.config.alert_min_priority)

    # ------------------------------------------------------------------ #
    # Formatting
    # ------------------------------------------------------------------ #
    @staticmethod
    def format_email(
        message: EmailMessage, result: AnalysisResult
    ) -> Tuple[str, str]:
        title = f"[{result.priority.upper()}] {message.subject or '(no subject)'}"
        lines = [
            f"From: {message.sender}",
            f"Priority: {result.priority.upper()} | Category: {result.category}",
            f"Summary: {result.summary}",
        ]
        if message.has_attachments:
            names = [n for n in message.attachment_names if n]
            shown = ", ".join(names[:3]) or "unnamed"
            extra = len(names) - 3
            suffix = f" (+{extra} more)" if extra > 0 else ""
            # Named for awareness only: attachments are never downloaded or
            # opened. The count comes from the parser, never from a fetch.
            lines.append(
                f"Attachments: {len(names)} ({shown}{suffix}) - not downloaded"
            )
        if result.deadlines:
            lines.append(f"Deadline: {', '.join(result.deadlines[:2])}")
        if result.phishing_flags:
            lines.append(f"⚠ Security: {', '.join(result.phishing_flags)}")
        lines.append(f"Suggested action: {result.suggested_action}")
        return title, "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Delivery
    # ------------------------------------------------------------------ #
    def _deliver(self, title: str, body: str, priority: str, dedup_key: str, message_id: str = "") -> str:
        """Send through all channels once, respecting dedup. Returns status."""
        delivered = False
        attempted = False
        for ch in self.channels:
            channel_key = f"{dedup_key}:{ch.name}" if dedup_key else ""
            if channel_key and self.db.notification_exists(channel_key):
                continue  # this email was already sent to this channel
            attempted = True
            ok, detail = ch.available()
            if not ok:
                self.db.add_notification(
                    channel=ch.name, title=title, body=body, priority=priority,
                    message_id=message_id, status="unavailable",
                    dedup_key=channel_key,
                )
                continue
            try:
                status = "sent" if ch.send(title, body, priority) else "failed"
            except Exception as exc:
                # One misbehaving channel must never abort the others.
                logger.warning("Notification channel %r failed: %s", ch.name, exc)
                status = "failed"
            if status == "sent":
                delivered = True
            self.db.add_notification(
                channel=ch.name, title=title, body=body, priority=priority,
                message_id=message_id, status=status, dedup_key=channel_key,
            )
        if not attempted:
            return "skipped_duplicate"
        return "sent" if delivered else "failed"

    def notify_email(
        self,
        message: EmailMessage,
        result: AnalysisResult,
        now: Optional[datetime] = None,
        *,
        allow_immediate: bool = True,
    ) -> str:
        """Apply policy and notify for a single analyzed email.

        ``now`` is injectable so quiet-hour behaviour is deterministic in
        tests (and reproducible when back-filling historical mail).

        ``allow_immediate`` is the alert-storm guard: a cycle that fetched a
        large backlog may have spent its immediate-alert budget, and this
        message is then batched into the digest instead of popping up. It is
        *never* dropped — batching only happens when a digest exists, so
        disabling digests can never silence an alert.
        """
        # Never alert twice for the same email.
        if message.message_id and self.db.notification_exists_for_message(
            message.message_id
        ):
            return "skipped_duplicate"

        dedup_key = f"email:{message.message_id}"

        if not self.should_alert(result.priority):
            if self.config.enable_digest:
                return self._queue_digest(message, result, now=now)
            return "below_threshold"

        if not allow_immediate and self.config.enable_digest:
            # This cycle already used its immediate-alert budget; batch it.
            # If that filled the batch and sent it, report the delivery.
            outcome = self._queue_digest(message, result, now=now)
            return "digest_sent" if outcome == "digest_sent" else "deferred_burst"

        if self.in_quiet_hours(now) and result.priority != "urgent":
            # Defer non-urgent items to the digest instead of popping up.
            if self.config.enable_digest:
                self._queue_digest(message, result, now=now)
            return "suppressed_quiet"

        title, body = self.format_email(message, result)
        return self._deliver(title, body, result.priority, dedup_key, message.message_id)

    # ------------------------------------------------------------------ #
    # Digest
    # ------------------------------------------------------------------ #
    def _queue_digest(
        self,
        message: EmailMessage,
        result: AnalysisResult,
        now: Optional[datetime] = None,
    ) -> str:
        """Queue a routine email, auto-flushing once the batch is full."""
        self._digest_queue.append(
            DigestItem(
                message_id=message.message_id,
                sender=message.sender_name or message.sender or message.sender_email,
                subject=message.subject,
                category=result.category,
            )
        )
        self._persist_digest_queue()
        if (
            len(self._digest_queue) >= self.config.digest_max_items
            and not self.in_quiet_hours(now)
        ):
            if self.flush_digest(now) == "sent":
                return "digest_sent"
        return "queued_digest"

    def _persist_digest_queue(self) -> None:
        """Remember which emails are still waiting, so a reboot cannot lose them.

        The message was already marked processed, so after a restart it would
        otherwise be skipped forever and never reported at all. Best-effort: a
        bookkeeping failure must not stop the notification itself.
        """
        try:
            ids = [item.message_id for item in self._digest_queue if item.message_id]
            self.db.set_state(
                DIGEST_QUEUE_STATE, json.dumps(ids[-DIGEST_QUEUE_MAX:])
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Could not persist the digest queue: %s", exc)

    def restore_pending(self) -> int:
        """Reload the digest queue left behind by a previous run.

        Returns how many items were restored. Content is re-read from the
        email table (decrypting it when encryption at rest is on) rather than
        from the state row, so no plaintext is duplicated in state.
        """
        raw = self.db.get_state(DIGEST_QUEUE_STATE)
        if not raw:
            return 0
        if not self.config.enable_digest:
            logger.warning(
                "Discarding %s pending digest item(s): ENABLE_DIGEST is false.",
                raw.count('"') // 2,
            )
            self.db.set_state(DIGEST_QUEUE_STATE, "[]")
            return 0
        try:
            ids = json.loads(raw)
        except (TypeError, ValueError):
            logger.warning("Ignoring a corrupt persisted digest queue.")
            self.db.set_state(DIGEST_QUEUE_STATE, "[]")
            return 0
        if not isinstance(ids, list):
            return 0

        restored: List[DigestItem] = []
        for value in ids[-DIGEST_QUEUE_MAX:]:
            if not isinstance(value, str) or not value:
                continue
            record = self.db.get_email(value)
            if record is None:  # the email row is gone; nothing to report
                continue
            restored.append(
                DigestItem(
                    message_id=record.message_id,
                    sender=record.sender_name or record.sender or record.sender_email,
                    subject=record.subject,
                    category=record.category,
                )
            )
        self._digest_queue = restored
        if restored:
            logger.info(
                "Restored %s pending digest item(s) after restart.", len(restored)
            )
        return len(restored)

    def flush_digest(self, now: Optional[datetime] = None) -> str:
        """Send one batched summary of the queued routine emails.

        Queued items are removed only once the batch was actually handed to
        the channels, and each batch is recorded under its own key instead of
        a per-day key. Otherwise a second batch on the same day (which the
        alert-storm guard makes likely) would be written off as a duplicate
        and those notifications would silently vanish.
        """
        if not self._digest_queue:
            return "empty"
        items = self._digest_queue[: self.config.digest_max_items]
        lines = [f"{len(items)} routine email(s):"]
        for item in items:
            lines.append(f"• [{item.category}] {item.sender} — {item.subject}")
        title = f"Daily digest ({len(items)} emails)"
        body = "\n".join(lines)
        stamp = (now or datetime.now()).strftime("%Y-%m-%d")
        status = self._deliver(title, body, "normal", None)
        if status == "failed":
            # Nothing was delivered; keep the queue so a later cycle retries.
            return status
        del self._digest_queue[: len(items)]
        self._persist_digest_queue()
        self.db.set_state(LAST_DIGEST_DATE, stamp)
        return status

    def maybe_flush_digest(self, now: Optional[datetime] = None) -> str:
        """Flush the digest if policy allows it right now.

        Rules: nothing to send -> "empty"; digest turned off -> "disabled"
        (the queue is kept while the service runs, so re-enabling resumes it;
        a restart while disabled discards it, see :meth:`restore_pending`);
        quiet hours -> "deferred_quiet"; a full batch -> send (it is due in
        its own right, exactly like the auto-flush in :meth:`_queue_digest`);
        already sent today -> "already_sent_today"; before the configured
        digest time -> "not_due"; otherwise send.

        The digest time is the *effective* one
        (:meth:`Config.effective_digest_minutes`): a ``DIGEST_HOUR`` that
        lands inside quiet hours is delivered when quiet hours end instead,
        so such a digest can never be starved into never firing.

        Fullness is checked in every cycle because the full-batch auto-flush
        only exists at the instant the Nth item is queued: a batch that
        filled up during quiet hours lost that trigger, and without this
        check it would wait for the digest hour even though
        ``DIGEST_MAX_ITEMS`` means "flush once it holds this many".
        """
        now = now or datetime.now()
        if not self._digest_queue:
            return "empty"
        if not self.config.enable_digest:
            # The toggle must bind the flush too, not only queueing and the
            # post-restart restore - otherwise turning the digest off from
            # the dashboard still lets an already-queued batch fire.
            return "disabled"
        if self.in_quiet_hours(now):
            return "deferred_quiet"
        if len(self._digest_queue) >= self.config.digest_max_items:
            # A full batch is due regardless of the digest hour or the
            # once-a-day marker (which only governs the scheduled send).
            return self.flush_digest(now)
        if self.db.get_state(LAST_DIGEST_DATE) == now.strftime("%Y-%m-%d"):
            return "already_sent_today"
        if now.hour * 60 + now.minute < self.config.effective_digest_minutes():
            return "not_due"
        return self.flush_digest(now)

    @property
    def digest_queue_size(self) -> int:
        return len(self._digest_queue)
