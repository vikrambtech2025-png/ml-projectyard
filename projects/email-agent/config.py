"""Validated configuration for the Email Reader & Notification Agent.

Design rules:
  * All secrets come from environment variables (optionally a local ``.env``
    file that is git-ignored). Nothing sensitive is hard-coded here.
  * Configuration is validated up front so misconfiguration fails loudly and
    early instead of at 3 a.m. inside the polling loop.
"""

from __future__ import annotations

import copy
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Mapping, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"

# Minimum necessary Gmail scope: read-only. No send/modify scopes are used,
# which also means the agent can never reply to or delete mail.
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off", ""}
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

VALID_PRIORITIES = ("urgent", "important", "normal")


class ConfigError(RuntimeError):
    """Raised when configuration is missing or invalid."""


def load_dotenv(path: Path | None = None) -> None:
    """Load a minimal ``KEY=VALUE`` .env file without third-party deps.

    Existing environment variables always win, so a real deployment can
    override the file. Missing file is not an error.
    """
    path = path or (PROJECT_ROOT / ".env")
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def _get_bool(name: str, default: bool = False) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    val = val.strip().lower()
    if val in _TRUE:
        return True
    if val in _FALSE:
        return False
    raise ConfigError(f"{name} must be a boolean (true/false), got {val!r}")


def _get_int(name: str, default: int) -> int:
    val = os.environ.get(name)
    if val is None or not val.strip():
        return default
    try:
        return int(val)
    except ValueError as exc:  # pragma: no cover - defensive
        raise ConfigError(f"{name} must be an integer, got {val!r}") from exc


def _resolve_path(value: str, default_dir: Path | None = None) -> Path:
    p = Path(value).expanduser()
    if p.is_absolute():
        return p
    base = default_dir or PROJECT_ROOT
    return base / p


def _norm_phone(value: str) -> str:
    """Normalize a phone number to E.164-ish form (digits plus a leading +)."""
    v = re.sub(r"[^\d+]", "", value or "")
    if not v:
        return ""
    if not v.startswith("+"):
        v = "+" + v
    return v


def _parse_time(name: str, value: str) -> str:
    value = (value or "").strip()
    if not _TIME_RE.match(value):
        raise ConfigError(f"{name} must be in HH:MM 24-hour format, got {value!r}")
    return value


# --------------------------------------------------------------------------- #
# Dashboard-editable settings (runtime overrides)
# --------------------------------------------------------------------------- #
# The dashboard can change a small, safe subset of configuration at runtime.
# Validation lives here (next to ``Config``) rather than in the dashboard or the
# scheduler so the rules can never drift between the two, and so a saved value
# is always re-validated before it is trusted.

def _setting_int(value: str, *, minimum: int, maximum: int | None = None) -> int:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("must be an integer") from exc
    if number < minimum:
        raise ValueError(f"must be >= {minimum}")
    if maximum is not None and number > maximum:
        raise ValueError(f"must be <= {maximum}")
    return number


def _setting_time(value: str) -> str:
    value = str(value or "").strip()
    if not _TIME_RE.match(value):
        raise ValueError(f"must be in HH:MM 24-hour format, got {value!r}")
    return value


def _setting_bool(value: str) -> bool:
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise ValueError(f"must be a boolean, got {value!r}")


def _setting_priority(value: str) -> str:
    text = str(value).strip().lower()
    if text not in ("urgent", "important"):
        raise ValueError(f"must be 'urgent' or 'important', got {value!r}")
    return text


#: Runtime-editable settings exposed by the dashboard. Maps the stored settings
#: key to ``(Config attribute, parser)``. The parser raises ``ValueError`` for an
#: invalid value, which the caller ignores (with a warning) rather than applying.
DASHBOARD_SETTINGS: dict[str, Tuple[str, Callable[[str], object]]] = {
    "poll_interval_seconds": (
        "poll_interval_seconds",
        lambda v: _setting_int(v, minimum=15),
    ),
    "alert_min_priority": ("alert_min_priority", _setting_priority),
    "quiet_hours_start": ("quiet_hours_start", _setting_time),
    "quiet_hours_end": ("quiet_hours_end", _setting_time),
    "enable_digest": ("enable_digest", _setting_bool),
    "digest_hour": ("digest_hour", lambda v: _setting_int(v, minimum=0, maximum=23)),
    "digest_max_items": ("digest_max_items", lambda v: _setting_int(v, minimum=1)),
    "max_alerts_per_cycle": (
        "max_alerts_per_cycle",
        lambda v: _setting_int(v, minimum=0),
    ),
}



@dataclass
class Config:
    """Immutable-ish runtime configuration."""

    # Gmail / OAuth
    gmail_credentials_file: Path = PROJECT_ROOT / "credentials.json"
    gmail_token_file: Path = PROJECT_ROOT / "token.json"
    gmail_scopes: List[str] = field(default_factory=lambda: [GMAIL_READONLY_SCOPE])
    gmail_user_id: str = "me"

    #: Live access over IMAP with a Gmail app password, as an alternative to
    #: the OAuth path (see imap_client.py). Read-only is enforced by opening
    #: the mailbox with ``readonly=True`` and fetching with ``BODY.PEEK[]``.
    gmail_imap_enabled: bool = False
    gmail_address: str = ""
    gmail_app_password: str = ""

    # Monitoring
    poll_interval_seconds: int = 300
    max_backoff_seconds: int = 1800
    database_path: Path = DATA_DIR / "email_agent.db"
    log_level: str = "INFO"
    # A 24/7 agent writes logs forever; cap the file so a long-running service
    # cannot fill the disk. Rolling keeps the most recent N files.
    log_max_bytes: int = 5_000_000
    log_backup_count: int = 3

    # Gmail sweep size. The agent never marks mail as read (read-only scope), so
    # an unread message stays in the query until it is processed; the limit
    # bounds how much is swept per cycle (and how big a burst is drained).
    gmail_backlog_limit: int = 200
    gmail_page_size: int = 100
    #: Treat mail received since the cursor as "newly received" even if the user
    #: already read it on another device between polls. Read-only scope means
    #: the agent can never mark mail read, so ``is:unread`` alone would silently
    #: drop anything opened before the next poll. The initial backlog sweep is
    #: still unread-only, so a fresh agent never replays the whole mailbox.
    gmail_include_read_new: bool = True

    # Privacy
    store_email_body: bool = False

    # Encryption at rest (opt-in; see secure_store.py). When enabled, sensitive
    # columns are encrypted before they touch the SQLite file.
    encrypt_at_rest: bool = False
    encryption_key: str = ""
    encryption_key_file: Path = DATA_DIR / "encryption.key"

    # Notifications
    enable_desktop_notifications: bool = True
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "07:00"
    enable_digest: bool = True
    digest_max_items: int = 10
    digest_hour: int = 20
    alert_min_priority: str = "important"
    #: Alert-storm protection. A first live sweep of a large unread backlog (the
    #: sweep limit can be 200) must not fire one notification per message: that
    #: buries the genuinely urgent mail and can get a chat bot rate-limited. At
    #: most this many immediate alerts per cycle; the overflow is batched into
    #: the digest rather than dropped. ``0`` disables the cap.
    max_alerts_per_cycle: int = 15

    # Telegram (opt-in)
    enable_telegram: bool = False
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # WhatsApp via CallMeBot free relay (opt-in)
    enable_whatsapp: bool = False
    whatsapp_phone: str = ""
    whatsapp_apikey: str = ""

    # Optional LLM (off by default)
    llm_provider: str = "none"
    allow_external_llm: bool = False
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""

    # Derived
    use_mock_source: bool = False

    @classmethod
    def from_env(cls, *, require_live: bool = False) -> "Config":
        """Build and validate a Config from the environment."""
        load_dotenv()
        cfg = cls(
            gmail_credentials_file=_resolve_path(
                os.environ.get("GMAIL_CREDENTIALS_FILE", "credentials.json")
            ),
            gmail_token_file=_resolve_path(
                os.environ.get("GMAIL_TOKEN_FILE", "token.json")
            ),
            gmail_user_id=os.environ.get("GMAIL_USER_ID", "me"),
            gmail_imap_enabled=_get_bool("GMAIL_IMAP_ENABLED", False),
            gmail_address=os.environ.get("GMAIL_ADDRESS", "").strip(),
            gmail_app_password=os.environ.get("GMAIL_APP_PASSWORD", "").strip(),
            poll_interval_seconds=_get_int("POLL_INTERVAL_SECONDS", 300),
            max_backoff_seconds=_get_int("MAX_BACKOFF_SECONDS", 1800),
            gmail_backlog_limit=_get_int("GMAIL_BACKLOG_LIMIT", 200),
            gmail_page_size=_get_int("GMAIL_PAGE_SIZE", 100),
            gmail_include_read_new=_get_bool("INCLUDE_READ_NEW", True),
            database_path=_resolve_path(
                os.environ.get("DATABASE_PATH", "data/email_agent.db")
            ),
            log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
            log_max_bytes=_get_int("LOG_MAX_BYTES", 5_000_000),
            log_backup_count=_get_int("LOG_BACKUP_COUNT", 3),
            store_email_body=_get_bool("STORE_EMAIL_BODY", False),
            encrypt_at_rest=_get_bool("ENCRYPT_AT_REST", False),
            encryption_key=os.environ.get("EMAIL_AGENT_ENCRYPTION_KEY", "").strip(),
            encryption_key_file=_resolve_path(
                os.environ.get("EMAIL_AGENT_KEY_FILE", "data/encryption.key")
            ),
            enable_desktop_notifications=_get_bool(
                "ENABLE_DESKTOP_NOTIFICATIONS", True
            ),
            quiet_hours_start=_parse_time(
                "QUIET_HOURS_START", os.environ.get("QUIET_HOURS_START", "22:00")
            ),
            quiet_hours_end=_parse_time(
                "QUIET_HOURS_END", os.environ.get("QUIET_HOURS_END", "07:00")
            ),
            enable_digest=_get_bool("ENABLE_DIGEST", True),
            digest_max_items=_get_int("DIGEST_MAX_ITEMS", 10),
            digest_hour=_get_int("DIGEST_HOUR", 20),
            alert_min_priority=os.environ.get(
                "ALERT_MIN_PRIORITY", "important"
            ).lower(),
            max_alerts_per_cycle=_get_int("MAX_ALERTS_PER_CYCLE", 15),
            enable_telegram=_get_bool("ENABLE_TELEGRAM", False),
            telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID", "").strip(),
            enable_whatsapp=_get_bool("ENABLE_WHATSAPP", False),
            whatsapp_phone=_norm_phone(os.environ.get("WHATSAPP_PHONE", "")),
            whatsapp_apikey=os.environ.get("WHATSAPP_APIKEY", "").strip(),
            llm_provider=os.environ.get("LLM_PROVIDER", "none").strip().lower(),
            allow_external_llm=_get_bool("ALLOW_EXTERNAL_LLM", False),
            llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
            llm_model=os.environ.get("LLM_MODEL", "").strip(),
            llm_base_url=os.environ.get("LLM_BASE_URL", "").strip(),
            use_mock_source=_get_bool("USE_MOCK_SOURCE", False),
        )
        cfg.validate(require_live=require_live)
        return cfg

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    def validate(self, *, require_live: bool = False) -> None:
        if self.poll_interval_seconds < 15:
            raise ConfigError(
                "POLL_INTERVAL_SECONDS must be >= 15 to respect Gmail API quotas"
            )
        if self.max_backoff_seconds < self.poll_interval_seconds:
            raise ConfigError(
                "MAX_BACKOFF_SECONDS must be >= POLL_INTERVAL_SECONDS"
            )
        if self.gmail_backlog_limit < 1:
            raise ConfigError("GMAIL_BACKLOG_LIMIT must be >= 1")
        if not 1 <= self.gmail_page_size <= 500:
            raise ConfigError(
                "GMAIL_PAGE_SIZE must be between 1 and 500, got "
                f"{self.gmail_page_size!r}"
            )
        if self.alert_min_priority not in ("urgent", "important"):
            raise ConfigError(
                "ALERT_MIN_PRIORITY must be 'urgent' or 'important', got "
                f"{self.alert_min_priority!r}"
            )
        if not 0 <= self.digest_hour <= 23:
            raise ConfigError(
                f"DIGEST_HOUR must be between 0 and 23, got {self.digest_hour!r}"
            )
        if self.log_max_bytes < 1024:
            raise ConfigError("LOG_MAX_BYTES must be >= 1024")
        if self.log_backup_count < 0:
            raise ConfigError("LOG_BACKUP_COUNT must be >= 0")
        if self.digest_max_items < 1:
            raise ConfigError("DIGEST_MAX_ITEMS must be >= 1")
        if self.max_alerts_per_cycle < 0:
            raise ConfigError("MAX_ALERTS_PER_CYCLE must be >= 0 (0 = unlimited)")
        if self.enable_telegram and not (
            self.telegram_bot_token and self.telegram_chat_id
        ):
            raise ConfigError(
                "ENABLE_TELEGRAM is true but TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID "
                "are not set"
            )
        if self.enable_whatsapp and not (
            self.whatsapp_phone and self.whatsapp_apikey
        ):
            raise ConfigError(
                "ENABLE_WHATSAPP is true but WHATSAPP_PHONE/WHATSAPP_APIKEY are "
                "not set. Get a free key from CallMeBot (see README)."
            )
        if self.encrypt_at_rest:
            # Fail loudly and early (not at 3 a.m.) if encryption cannot work.
            from secure_store import EncryptionError, FieldCipher

            if self.encryption_key:
                try:
                    FieldCipher(self.encryption_key)
                except EncryptionError as exc:
                    raise ConfigError(f"ENCRYPT_AT_REST: {exc}") from exc
        if self.llm_provider != "none":
            if not self.allow_external_llm:
                raise ConfigError(
                    "LLM_PROVIDER is set but ALLOW_EXTERNAL_LLM is false. "
                    "External AI processing requires explicit informed consent."
                )
            if not self.llm_api_key:
                raise ConfigError("LLM_PROVIDER is set but LLM_API_KEY is empty")
        if self.gmail_imap_enabled and not (
            self.gmail_address and self.gmail_app_password
        ):
            raise ConfigError(
                "GMAIL_IMAP_ENABLED is true but GMAIL_ADDRESS/GMAIL_APP_PASSWORD "
                "are not set. Create an app password (README section 5)."
            )
        if require_live:
            if not self.gmail_credentials_file.exists():
                raise ConfigError(
                    f"Gmail credentials file not found: "
                    f"{self.gmail_credentials_file}. See README for setup."
                )

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @property
    def external_llm_enabled(self) -> bool:
        return self.llm_provider != "none" and self.allow_external_llm

    def build_cipher(self):
        """Return a :class:`secure_store.FieldCipher`, or None when disabled.

        Only called by the code paths that actually open the database, so the
        key file is created lazily on first real use.
        """
        from secure_store import build_cipher

        return build_cipher(
            encrypt_at_rest=self.encrypt_at_rest,
            key=self.encryption_key,
            key_file=self.encryption_key_file,
        )

    def quiet_hours_span(self):
        """Return (start_hour_min, end_hour_min) as minutes since midnight."""
        sh, sm = (int(x) for x in self.quiet_hours_start.split(":"))
        eh, em = (int(x) for x in self.quiet_hours_end.split(":"))
        return sh * 60 + sm, eh * 60 + em

    def effective_digest_minutes(self) -> int:
        """Minute-of-day at which the daily digest becomes due.

        A ``digest_hour`` that falls *inside* the quiet-hours window could
        otherwise never fire: at the scheduled moment the quiet gate defers
        the send, and every later moment reads "not_due" (the hour has
        already passed) until the next attempt lands inside quiet hours
        again. The due time is therefore shifted to the end of the quiet
        window that swallows it, so the digest goes out at the first moment
        delivery is allowed. Returns minutes since midnight, like
        :meth:`quiet_hours_span`.
        """
        start, end = self.quiet_hours_span()
        scheduled = self.digest_hour * 60
        if start == end:
            return scheduled  # quiet hours disabled
        in_quiet = (
            start <= scheduled < end
            if start < end
            else scheduled >= start or scheduled < end
        )
        return end if in_quiet else scheduled

    def ensure_dirs(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.gmail_token_file.parent.mkdir(parents=True, exist_ok=True)
        if self.encrypt_at_rest:
            self.encryption_key_file.parent.mkdir(parents=True, exist_ok=True)


def apply_dashboard_settings(
    config: "Config", settings: Mapping[str, str]
) -> Tuple["Config", List[str], List[str]]:
    """Overlay dashboard-saved settings onto ``config``.

    Returns ``(effective_config, applied, warnings)``. Each key in
    :data:`DASHBOARD_SETTINGS` that the user saved is parsed and validated
    independently, so one mistyped value cannot discard the others. Anything
    invalid is skipped and reported in ``warnings`` (never fatal, never a
    silent change). The input ``config`` is not mutated; on any failure the
    original is returned so the caller keeps the last known-good settings.
    """
    if not settings:
        return config, [], []

    candidate = copy.copy(config)
    applied: List[str] = []
    warnings: List[str] = []
    for key, (attr, parse) in DASHBOARD_SETTINGS.items():
        raw = settings.get(key)
        if raw is None or raw == "":
            continue
        try:
            value = parse(raw)
        except (TypeError, ValueError) as exc:
            warnings.append(f"ignoring {key}={raw!r}: {exc}")
            continue
        current = getattr(candidate, attr)
        if current != value:
            setattr(candidate, attr, value)
            applied.append(f"{key}: {current} -> {value}")

    if not applied:
        return config, [], warnings

    # Safety net for cross-field rules (e.g. poll interval vs max backoff) that
    # per-value parsing cannot see. If the combination is invalid, keep the
    # previous configuration rather than half-applying the change.
    try:
        candidate.validate()
    except ConfigError as exc:
        warnings.append(f"keeping previous settings: {exc}")
        return config, [], warnings
    return candidate, applied, warnings


def priority_rank(priority: str) -> int:
    """Higher rank = more important. Unknown priorities rank lowest."""
    return {"urgent": 2, "important": 1, "normal": 0}.get(priority, 0)

def priority_at_least(priority: str, threshold: str) -> bool:
    return priority_rank(priority) >= priority_rank(threshold)
