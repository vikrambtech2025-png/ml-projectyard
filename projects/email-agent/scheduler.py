"""Continuous monitoring scheduler.

Runs a resilient polling loop:
  * efficient, configurable polling interval,
  * resumable after restart (state lives in SQLite, not in memory),
  * automatic retry with exponential backoff on network/API failures,
  * health logging so silent failure is impossible,
  * clean shutdown on Ctrl+C.

Run it directly:  ``python scheduler.py --mock --once``
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import signal
import sys
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from ai_analyzer import EmailAnalyzer, build_analyzer
from config import Config, apply_dashboard_settings, priority_rank
from database import Database, utcnow_iso
from email_client import EmailSource, EmailSourceError, build_source
from notification_service import NotificationService

logger = logging.getLogger("email_agent")

STATE_LAST_SYNC = "last_sync"
STATE_LAST_ERROR = "last_error"
STATE_HEALTH = "health"
STATE_RUNS = "run_count"
#: Highest Gmail ``internalDate`` (ms) already swept, so restarts resume
#: incrementally instead of re-reading the whole unread set.
STATE_MAIL_CURSOR = "mail_cursor"


def configure_logging(
    level: str,
    log_file: Optional[str] = None,
    *,
    max_bytes: int = 5_000_000,
    backup_count: int = 3,
) -> None:
    stream = sys.stdout
    # Keep emoji/unicode in alerts from killing the log stream on cp1252.
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError, OSError):  # pragma: no cover
        pass
    handlers: list[logging.Handler] = [logging.StreamHandler(stream)]
    if log_file:
        # Rotate instead of growing without bound: a service that runs 24/7 for
        # months would otherwise eventually fill the disk and die.
        handlers.append(
            logging.handlers.RotatingFileHandler(
                log_file,
                maxBytes=max(1024, int(max_bytes)),
                backupCount=max(0, int(backup_count)),
                encoding="utf-8",
            )
        )
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        handlers=handlers,
        force=True,
    )


class MonitorService:
    """Ties the source, analyzer, database, and notifier together."""

    def __init__(
        self,
        config: Config,
        *,
        source: Optional[EmailSource] = None,
        analyzer: Optional[EmailAnalyzer] = None,
        notifier: Optional[NotificationService] = None,
        db: Optional[Database] = None,
    ):
        self.config = config
        config.ensure_dirs()
        self.db = db or Database(
            config.database_path, cipher=config.build_cipher()
        )
        self._apply_dashboard_settings()
        self.source = source or build_source(config)
        self.analyzer = analyzer or build_analyzer(config)
        self.notifier = notifier or NotificationService(config, self.db)
        # Keep an injected notifier consistent with the effective config.
        self.notifier.config = self.config
        self._wire_cursor_store()
        # Recover any mail that was queued for the digest but never sent before
        # a restart; the message is already marked processed, so without this it
        # would be skipped forever and never reported.
        try:
            restored = self.notifier.restore_pending()
            if restored:
                logger.info(
                    "Recovered %s un-notified email(s) from the digest queue.",
                    restored,
                )
        except Exception:  # pragma: no cover - defensive
            logger.warning("Could not restore the digest queue.", exc_info=True)
        logger.info(
            "Encryption at rest: %s",
            "enabled" if self.db.encryption_enabled else "disabled",
        )
        self._stop = False

    # ------------------------------------------------------------------ #
    # Dashboard-provided overrides
    # ------------------------------------------------------------------ #
    def _wire_cursor_store(self) -> None:
        """Let the source remember how far it has read (survives restarts).

        Idempotent and best-effort: a source that cannot resume incrementally
        simply ignores the hook.
        """
        try:
            self.source.set_cursor_store(
                lambda: self.db.get_state(STATE_MAIL_CURSOR),
                lambda value: self.db.set_state(STATE_MAIL_CURSOR, str(value)),
            )
        except Exception:  # pragma: no cover - defensive
            logger.warning("Could not wire the mail cursor store.", exc_info=True)

    def _apply_dashboard_settings(self) -> None:
        """Apply values the user saved in the dashboard's Settings tab.

        Environment variables provide the defaults; anything explicitly
        saved in the dashboard is treated as a deliberate user choice and
        overrides them for this run. Validation lives in
        :func:`config.apply_dashboard_settings`; each invalid value is ignored
        with a warning (never fatal), and the other overrides still apply.
        """
        settings = self.db.get_all_settings()
        if not settings:
            return

        candidate, applied, warnings = apply_dashboard_settings(
            self.config, settings
        )
        for warning in warnings:
            logger.warning("Dashboard settings: %s", warning)
        if not applied:
            return

        self.config = candidate
        for change in applied:
            logger.info("Dashboard setting applied: %s", change)
        # Keep the notifier pointed at the same (possibly replaced) config so a
        # live settings change actually reaches the alert policy.
        notifier = getattr(self, "notifier", None)
        if notifier is not None:
            notifier.config = self.config

    # ------------------------------------------------------------------ #
    # Single cycle
    # ------------------------------------------------------------------ #
    def run_once(self, max_results: Optional[int] = None) -> dict:
        """Fetch, deduplicate, analyze, persist, and notify. Returns a summary.

        This is the unit of work; ``run_forever`` simply calls it on a timer.
        It never raises for recoverable problems — the caller decides policy.
        ``max_results`` caps how many messages are swept this cycle; ``None``
        uses ``GMAIL_BACKLOG_LIMIT`` from the configuration.
        """
        from email_processor import EmailProcessor

        # Re-read the dashboard's saved settings every cycle so a changed poll
        # interval or alert threshold takes effect without a restart.
        self._apply_dashboard_settings()

        processor = EmailProcessor(self.db)
        stats = {
            "fetched": 0, "new": 0, "notified": 0,
            "skipped": 0, "errors": 0, "deferred": 0,
        }

        try:
            messages = self.source.fetch_new(max_results=max_results)
        except EmailSourceError as exc:
            self.db.set_state(STATE_LAST_ERROR, str(exc))
            health = {
                "ok": False,
                "detail": str(exc),
                "at": utcnow_iso(),
                "retryable": getattr(exc, "retryable", True),
            }
            self.db.set_state(STATE_HEALTH, _json(health))
            logger.debug("Fetch failed: %s", exc)
            raise

        stats["fetched"] = len(messages)
        fresh = processor.filter_new(messages)
        stats["skipped"] = len(messages) - len(fresh)

        # Phase 1: analyze and persist everything first. One malformed email
        # cannot stop the rest, and only after the whole cycle is stored can we
        # choose which messages deserve to interrupt the user.
        analysed: list = []
        for message in fresh:
            try:
                result = self.analyzer.analyze(message)
                record = self.analyzer.to_record(message, result)
                self.db.save_email(record)
                analysed.append((message, result))
                stats["new"] += 1
            except Exception as exc:  # one bad email must not stop the loop
                stats["errors"] += 1
                logger.exception("Error processing %s: %s", message.message_id, exc)

        # Phase 2: alert. Sort by severity, then newest first, and cap the
        # number of immediate alerts: a first sweep of a big unread backlog
        # must not fire hundreds of pop-ups and bury the urgent ones. Whatever
        # the cap leaves over is batched into the digest, never dropped.
        analysed.sort(
            key=lambda item: (
                priority_rank(item[1].priority),
                item[0].received_at or "",
            ),
            reverse=True,
        )
        budget = self.config.max_alerts_per_cycle or len(analysed)
        for index, (message, result) in enumerate(analysed):
            try:
                status = self.notifier.notify_email(
                    message, result, allow_immediate=index < budget
                )
                if status == "sent":
                    stats["notified"] += 1
                elif status == "deferred_burst":
                    stats["deferred"] += 1
                logger.info(
                    "Processed %s [%s/%s] %s -> %s",
                    message.message_id, result.category, result.priority,
                    message.subject[:60], status,
                )
            except Exception as exc:  # a bad channel must not stop the loop
                stats["errors"] += 1
                logger.exception("Error notifying %s: %s", message.message_id, exc)

        self.db.set_state(STATE_LAST_SYNC, utcnow_iso())
        self.db.set_state(STATE_LAST_ERROR, "")
        self.db.set_state(STATE_RUNS, str(self._increment_runs()))
        health = self._safe_health()
        stored = {
            "ok": bool(health.get("ok", True)),
            "detail": health.get("detail", ""),
            "at": utcnow_iso(),
            "stats": stats,
        }
        if health.get("sweep") is not None:
            stored["sweep"] = health["sweep"]
        self.db.set_state(STATE_HEALTH, _json(stored))
        return stats

    def _increment_runs(self) -> int:
        try:
            return int(self.db.get_state(STATE_RUNS, "0") or "0") + 1
        except ValueError:
            return 1

    def _safe_health(self) -> dict:
        """Source health as a dict. Best-effort: a health check never raises."""
        try:
            health = self.source.health()
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Source health check failed: %s", exc)
            return {"ok": False, "detail": f"health check failed: {exc}"}
        return health if isinstance(health, dict) else {"detail": str(health)}

    # ------------------------------------------------------------------ #
    # Continuous loop
    # ------------------------------------------------------------------ #
    def run_forever(
        self,
        max_results: Optional[int] = None,
        *,
        max_cycles: Optional[int] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ) -> None:
        """Poll continuously (or for ``max_cycles`` cycles, used by tests).

        On success the configured polling interval is used. On failure the
        wait doubles up to ``MAX_BACKOFF_SECONDS`` and honours a server
        ``Retry-After`` hint. Non-retryable errors (expired credentials,
        missing config) are logged loudly but still backed off, so the agent
        never hot-loops.
        """
        sleep = sleep_fn or self._sleep
        last_sync = self.db.get_state(STATE_LAST_SYNC)
        logger.info(
            "Monitoring started (interval=%ss). Resuming; last_sync=%s",
            self.config.poll_interval_seconds,
            last_sync or "never",
        )
        logger.info("Source health: %s", self._safe_health())

        backoff = self.config.poll_interval_seconds
        cycles = 0
        while not self._stop:
            if max_cycles is not None and cycles >= max_cycles:
                break
            cycles += 1
            try:
                stats = self.run_once(max_results=max_results)
                logger.info("Cycle complete: %s", stats)
                backoff = self.config.poll_interval_seconds  # reset on success
            except EmailSourceError as exc:
                wait = backoff
                retry_after = getattr(exc, "retry_after", None)
                if retry_after:
                    wait = max(wait, float(retry_after))
                if getattr(exc, "retryable", True):
                    logger.warning(
                        "Transient failure, backing off %ss: %s", wait, exc
                    )
                else:
                    logger.error(
                        "Non-retryable fetch error (needs attention), "
                        "backing off %ss: %s",
                        wait,
                        exc,
                    )
                sleep(wait)
                backoff = min(backoff * 2, self.config.max_backoff_seconds)
                continue
            except Exception as exc:  # unexpected: log, record, keep running
                logger.exception("Unexpected error in cycle: %s", exc)
                try:
                    self.db.set_state(
                        STATE_LAST_ERROR, f"{type(exc).__name__}: {exc}"
                    )
                    self.db.set_state(STATE_HEALTH, _json({
                        "ok": False,
                        "detail": f"unexpected error: {exc}",
                        "at": utcnow_iso(),
                        "retryable": True,
                    }))
                except Exception:  # never let bookkeeping kill the loop
                    logger.warning("Could not record health after an unexpected error.")
                sleep(backoff)
                backoff = min(backoff * 2, self.config.max_backoff_seconds)
                continue

            self._flush_digest()

            if max_cycles is not None and cycles >= max_cycles:
                break
            sleep(self.config.poll_interval_seconds)

        logger.info("Monitoring stopped cleanly.")

    def _flush_digest(self) -> None:
        """Send the routine-mail digest when policy allows. Never fatal."""
        try:
            status = self.notifier.maybe_flush_digest()
            if status == "sent":
                logger.info("Routine digest sent.")
            elif status not in ("empty", "not_due", "already_sent_today"):
                logger.debug("Digest not sent this cycle: %s", status)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Digest flush failed: %s", exc)

    def _sleep(self, seconds: float) -> None:
        """Interruptible sleep so Ctrl+C is responsive."""
        end = time.monotonic() + seconds
        while not self._stop and time.monotonic() < end:
            time.sleep(min(1.0, end - time.monotonic()))

    def request_stop(self, *_: object) -> None:
        self._stop = True
        logger.info("Stop requested; finishing current cycle...")

    def close(self) -> None:
        self.db.close()


def _json(obj: dict) -> str:
    import json

    return json.dumps(obj)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Email Reader & Notification Agent")
    parser.add_argument("--once", action="store_true", help="run a single cycle and exit")
    parser.add_argument("--mock", action="store_true", help="use offline mock emails")
    parser.add_argument("--interval", type=int, help="polling interval in seconds")
    parser.add_argument(
        "--limit",
        type=int,
        help="max messages to sweep per cycle (default GMAIL_BACKLOG_LIMIT)",
    )
    parser.add_argument("--log-file", help="also write logs to this file")
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="run the preflight self-check and exit (no monitoring)",
    )
    parser.add_argument(
        "--authorize",
        action="store_true",
        help="complete Gmail OAuth consent (read-only), verify it, and exit",
    )
    args = parser.parse_args(argv)

    if args.doctor:
        import doctor

        return doctor.main(["--mock"] if args.mock else [])

    config = Config.from_env()
    if args.mock:
        config.use_mock_source = True
    if args.authorize:
        # The consent step is always the live path, never the mock source.
        from email_client import authorize_gmail

        config.use_mock_source = False
        configure_logging(
            config.log_level,
            args.log_file,
            max_bytes=config.log_max_bytes,
            backup_count=config.log_backup_count,
        )
        return authorize_gmail(config)
    if args.interval:
        config.poll_interval_seconds = max(15, args.interval)
    if args.limit:
        config.gmail_backlog_limit = max(1, args.limit)

    configure_logging(
        config.log_level,
        args.log_file,
        max_bytes=config.log_max_bytes,
        backup_count=config.log_backup_count,
    )
    service = MonitorService(config)

    if not args.once:
        signal.signal(signal.SIGINT, service.request_stop)
        try:
            signal.signal(signal.SIGTERM, service.request_stop)
        except (AttributeError, ValueError):  # pragma: no cover
            pass

    try:
        if args.once:
            try:
                stats = service.run_once()
            except EmailSourceError as exc:
                logger.error(
                    "Single cycle failed%s: %s",
                    "" if getattr(exc, "retryable", True) else " (needs attention)",
                    exc,
                )
                return 1
            except Exception as exc:  # unexpected: clean exit code, full traceback logged
                logger.exception("Single cycle failed unexpectedly: %s", exc)
                return 1
            logger.info("Single-cycle result: %s", stats)
        else:
            service.run_forever()
    finally:
        service.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
