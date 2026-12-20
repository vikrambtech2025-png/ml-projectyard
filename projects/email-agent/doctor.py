"""Preflight self-check ("doctor") for the Email Reader & Notification Agent.

Before the first live run - and any time something looks wrong - this answers a
single question: *is this machine ready to monitor mail, and if not, exactly
what do I do next?*

Properties:

* **Offline.** It never touches the network and never starts an OAuth consent
  flow; it only reads files and inspects the local environment.
* **Secret-safe.** It reports *whether* credentials and tokens are present and
  usable, never their contents.
* **Actionable.** Every problem carries the concrete next command.

Usage::

    python doctor.py            # human-readable report
    python doctor.py --mock     # pretend the offline mock source is configured
    python doctor.py --json      # machine-readable
    python scheduler.py --doctor # convenience alias

Complete the live consent separately with::

    python scheduler.py --authorize   # browser consent (read-only) + scope check

Exit code 0 means "no blocking problem"; 1 means at least one FAIL.
"""

from __future__ import annotations

import argparse
import copy
import importlib.metadata
import importlib.util
import json
import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:  # allow `python doctor.py` from anywhere
    sys.path.insert(0, str(PROJECT_ROOT))

from config import Config, ConfigError  # noqa: E402

#: ``(import name, distribution name, what it enables)``.
OPTIONAL_DEPENDENCIES = [
    ("googleapiclient", "google-api-python-client", "live Gmail access"),
    ("google_auth_oauthlib", "google-auth-oauthlib", "Gmail OAuth consent"),
    ("streamlit", "streamlit", "the dashboard (app.py)"),
    ("plyer", "plyer", "Windows desktop toasts"),
    ("cryptography", "cryptography", "encryption at rest"),
]

STATUS_SYMBOLS = {"ok": "OK", "info": "INFO", "warn": "WARN", "fail": "FAIL"}


@dataclass
class Check:
    """One preflight finding."""

    name: str
    status: str  # "ok" | "info" | "warn" | "fail"
    detail: str
    fix: str = ""


# --------------------------------------------------------------------------- #
# Individual checks
# --------------------------------------------------------------------------- #
def _installed_version(module_name: str, dist_name: str) -> Optional[str]:
    """Return the distribution version if importable, else ``None``."""
    try:
        if importlib.util.find_spec(module_name) is None:
            return None
    except (ImportError, ValueError):  # pragma: no cover - defensive
        return None
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:  # pragma: no cover
        return "installed"


def _check_python() -> Check:
    return Check(
        "python",
        "ok",
        f"Python {platform.python_version()} on {platform.system()} "
        f"({platform.machine()})",
    )


def _check_dependencies(config: Optional[Config]) -> Check:
    present, missing = [], []
    for module_name, dist_name, purpose in OPTIONAL_DEPENDENCIES:
        version = _installed_version(module_name, dist_name)
        if version is None:
            missing.append((dist_name, purpose))
        else:
            present.append(f"{dist_name} {version}")

    detail = "; ".join(present) if present else "no optional packages installed"
    if not missing:
        return Check("dependencies", "ok", detail)

    # A missing package is only blocking when the current configuration needs
    # it; otherwise it just means one feature is unavailable.
    needed = set()
    if config is not None:
        if not config.use_mock_source:
            needed |= {"google-api-python-client", "google-auth-oauthlib"}
        if config.encrypt_at_rest:
            needed.add("cryptography")
    blocking = [dist for dist, _ in missing if dist in needed]
    status = "fail" if blocking else "warn"
    listed = ", ".join(f"{dist} ({purpose})" for dist, purpose in missing)
    return Check(
        "dependencies",
        status,
        f"missing: {listed}",
        fix=".venv\\Scripts\\python.exe -m pip install -r requirements.txt",
    )


def _check_config(config: Config) -> Check:
    mode = "mock (offline)" if config.use_mock_source else "live Gmail"
    digest = f"digest {'on' if config.enable_digest else 'off'} @{config.digest_hour}:00"
    if config.enable_digest:
        effective = config.effective_digest_minutes()
        scheduled = config.digest_hour * 60
        if effective != scheduled:
            digest += f" (inside quiet hours -> delivered {effective // 60:02d}:{effective % 60:02d})"
    detail = (
        f"{mode}; poll {config.poll_interval_seconds}s; "
        f"alert >= {config.alert_min_priority}; "
        f"quiet {config.quiet_hours_start}-{config.quiet_hours_end}; "
        f"{digest}; "
        f"encryption {'on' if config.encrypt_at_rest else 'off'}"
    )
    return Check("config", "ok", detail)


def _check_imap(config: Config) -> Check:
    """Verify the app-password IMAP path when it is the selected source."""
    if config.use_mock_source:
        return Check("imap", "info", "mock mode: IMAP not used")
    if not config.gmail_imap_enabled:
        return Check("imap", "info", "disabled (using OAuth)")
    from imap_client import normalize_app_password

    address = (config.gmail_address or "").strip()
    password = normalize_app_password(config.gmail_app_password)
    if not address:
        return Check(
            "imap",
            "fail",
            "GMAIL_IMAP_ENABLED is true but GMAIL_ADDRESS is empty",
            fix="set GMAIL_ADDRESS in .env (README section 5b)",
        )
    if not password:
        return Check(
            "imap",
            "fail",
            "GMAIL_IMAP_ENABLED is true but GMAIL_APP_PASSWORD is empty",
            fix=(
                "create an app password at "
                "https://myaccount.google.com/apppasswords and put it in .env"
            ),
        )
    if len(password) != 16:
        return Check(
            "imap",
            "warn",
            f"app password for {address} is {len(password)} chars (expected 16)",
            fix="re-check the app password; copy the 16-character value exactly",
        )
    return Check(
        "imap",
        "ok",
        f"configured for {address} (read-only; connect happens on the first run)",
    )


def _check_credentials(config: Config) -> Check:
    path = config.gmail_credentials_file
    if config.use_mock_source:
        return Check("credentials", "info", f"mock mode: {path.name} not needed")
    if config.gmail_imap_enabled:
        return Check(
            "credentials",
            "info",
            f"IMAP mode: {path.name} not needed",
        )

    if not path.exists():
        return Check(
            "credentials",
            "fail",
            f"{path} not found",
            fix=(
                "create a Google Cloud 'Desktop app' OAuth client, download its "
                "JSON and save it here as credentials.json (README section 5)"
            ),
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return Check(
            "credentials",
            "fail",
            f"{path.name} is not valid JSON ({exc.__class__.__name__})",
            fix="download the OAuth client JSON again (must be the 'Desktop app' type)",
        )
    if not isinstance(data, dict) or not ("installed" in data or "web" in data):
        return Check(
            "credentials",
            "fail",
            f"{path.name} has no 'installed' client section",
            fix="re-download the client as type 'Desktop app'",
        )
    kind = "installed" if "installed" in data else "web"
    block = data.get(kind)
    block = block if isinstance(block, dict) else {}
    if not block.get("client_id") or not block.get("client_secret"):
        return Check(
            "credentials",
            "fail",
            f"{path.name} is missing client_id/client_secret",
            fix="re-download the OAuth client JSON",
        )
    if kind == "web":
        return Check(
            "credentials",
            "warn",
            f"{path.name} is a 'web' client; the desktop consent flow expects 'installed'",
            fix="create a 'Desktop app' OAuth client instead",
        )
    return Check("credentials", "ok", f"{path.name} is a desktop OAuth client")


def _check_token(config: Config) -> Check:
    path = config.gmail_token_file
    if config.use_mock_source:
        return Check("oauth token", "info", f"mock mode: {path.name} not needed")
    if config.gmail_imap_enabled:
        return Check("oauth token", "info", f"IMAP mode: {path.name} not needed")
    if not path.exists():
        return Check(
            "oauth token",
            "info",
            f"{path.name} not present yet - the first live run opens the browser consent",
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return Check(
            "oauth token",
            "warn",
            f"{path.name} is unreadable and will be recreated on the next run",
        )
    if not isinstance(data, dict) or not data.get("refresh_token"):
        return Check(
            "oauth token",
            "warn",
            f"{path.name} has no refresh_token; a fresh consent is needed "
            "(delete the file and re-run)",
        )
    # Least privilege: the token must grant gmail.readonly and nothing wider.
    # The agent asks only for read-only, but a token produced elsewhere (or an
    # old consent) can still carry send/modify power, which must be caught
    # before a live run is trusted.
    from email_client import token_scope_status

    status = token_scope_status(data)
    if not status["known"]:
        return Check(
            "oauth token",
            "info",
            f"{path.name} does not record its scopes; least privilege cannot "
            "be verified (delete it and re-consent if unsure)",
        )
    if status["missing"] or status["excess"]:
        problems = []
        if status["missing"]:
            problems.append("does not grant gmail.readonly")
        if status["excess"]:
            problems.append(
                "grants more than read-only: " + ", ".join(status["excess"])
            )
        return Check(
            "oauth token",
            "warn",
            f"{path.name} " + "; ".join(problems),
            fix="delete token.json and run: python scheduler.py --authorize",
        )
    return Check(
        "oauth token", "ok", f"{path.name} can auto-refresh (read-only scope)"
    )


def _check_database(config: Config) -> Check:
    try:
        config.ensure_dirs()
        from database import Database

        db = Database(config.database_path, cipher=config.build_cipher())
    except Exception as exc:
        return Check(
            "database",
            "fail",
            f"cannot open {config.database_path}: {exc}",
            fix="check the folder is writable and the ENCRYPT_AT_REST settings are correct",
        )
    try:
        count = db.count_emails()
        last_sync = db.get_state("last_sync")
    except Exception as exc:
        db.close()
        return Check(
            "database",
            "fail",
            f"cannot read {config.database_path.name}: {exc}",
            fix="delete the database file to start fresh (state will be rebuilt)",
        )
    db.close()
    detail = f"{config.database_path.name}: {count} email(s)"
    detail += f"; last sync {last_sync}" if last_sync else "; never synced"
    return Check("database", "ok", detail)


def _check_notifications(config: Config) -> Check:
    from notification_service import (
        TelegramChannel,
        WhatsAppChannel,
        WindowsDesktopChannel,
    )

    desktop_ok, desktop_note = WindowsDesktopChannel().available()
    parts = [f"desktop={desktop_note}"]

    if config.enable_telegram:
        ok, note = TelegramChannel(
            config.telegram_bot_token, config.telegram_chat_id
        ).available()
        parts.append(f"telegram={'ready' if ok else note}")
    else:
        parts.append("telegram=disabled")

    if config.enable_whatsapp:
        ok, note = WhatsAppChannel(
            config.whatsapp_phone, config.whatsapp_apikey
        ).available()
        parts.append(f"whatsapp={'ready' if ok else note}")
    else:
        parts.append("whatsapp=disabled")

    return Check(
        "notifications",
        "ok" if desktop_ok else "warn",
        "; ".join(parts),
    )


def _check_encryption(config: Config) -> Check:
    if not config.encrypt_at_rest:
        return Check(
            "encryption",
            "info",
            "off (set ENCRYPT_AT_REST=true to encrypt email content at rest)",
        )
    try:
        cipher = config.build_cipher()
    except Exception as exc:
        return Check(
            "encryption",
            "fail",
            f"ENCRYPT_AT_REST is on but the cipher could not be built: {exc}",
            fix="check EMAIL_AGENT_ENCRYPTION_KEY / EMAIL_AGENT_KEY_FILE, or set ENCRYPT_AT_REST=false",
        )
    if cipher is None:
        return Check("encryption", "fail", "ENCRYPT_AT_REST is on but no cipher was built")
    return Check("encryption", "ok", "enabled (sensitive columns encrypted)")


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def run_checks(
    config: Optional[Config] = None, *, force_mock: bool = False
) -> List[Check]:
    """Run every preflight check and return the findings.

    Never raises for an ordinary misconfiguration: a bad ``.env`` becomes a FAIL
    check so the report still renders the rest.
    """
    checks: List[Check] = [_check_python()]

    if config is None:
        try:
            config = Config.from_env()
        except ConfigError as exc:
            checks.append(
                Check(
                    "config",
                    "fail",
                    str(exc),
                    fix="fix the value in .env (see .env.example) and re-run",
                )
            )
            checks.append(_check_dependencies(None))
            return checks
        except Exception as exc:  # pragma: no cover - defensive
            checks.append(Check("config", "fail", f"unexpected config error: {exc}"))
            checks.append(_check_dependencies(None))
            return checks

    if force_mock:
        config = copy.copy(config)
        config.use_mock_source = True

    checks.append(_check_config(config))
    checks.append(_check_dependencies(config))
    checks.append(_check_credentials(config))
    checks.append(_check_imap(config))
    checks.append(_check_token(config))
    checks.append(_check_database(config))
    checks.append(_check_notifications(config))
    checks.append(_check_encryption(config))
    return checks


def format_report(checks: List[Check]) -> str:
    lines = ["Email Agent doctor", "=" * 17, ""]
    for check in checks:
        symbol = STATUS_SYMBOLS.get(check.status, check.status.upper())
        lines.append(f"[{symbol:<4}] {check.name:<13} {check.detail}")
        if check.fix:
            lines.append(f"{'':6} fix: {check.fix}")
    counts = {status: 0 for status in STATUS_SYMBOLS}
    for check in checks:
        counts[check.status] = counts.get(check.status, 0) + 1
    lines.append("")
    lines.append(
        "Summary: {ok} ok, {warn} warn, {info} info, {fail} fail".format(
            ok=counts.get("ok", 0),
            warn=counts.get("warn", 0),
            info=counts.get("info", 0),
            fail=counts.get("fail", 0),
        )
    )
    if counts.get("fail", 0) == 0:
        lines.append("No blocking problems found.")
    else:
        lines.append("Fix the FAIL items above before a live run.")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="doctor", description="Preflight self-check for the Email Agent"
    )
    parser.add_argument(
        "--mock", action="store_true", help="assume the offline mock source"
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    checks = run_checks(force_mock=args.mock)
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "name": c.name,
                        "status": c.status,
                        "detail": c.detail,
                        "fix": c.fix,
                    }
                    for c in checks
                ],
                indent=2,
            )
        )
    else:
        print(format_report(checks))
    return 1 if any(c.status == "fail" for c in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
