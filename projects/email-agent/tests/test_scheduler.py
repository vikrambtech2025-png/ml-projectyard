"""Scheduler: single-cycle processing, resumability, and graceful behaviour."""

import logging
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Config, ConfigError  # noqa: E402
from database import Database  # noqa: E402
from email_client import EmailSource, EmailSourceError, MockEmailSource  # noqa: E402
from notification_service import ConsoleChannel, NotificationService  # noqa: E402
from scheduler import MonitorService, configure_logging, main  # noqa: E402


def build_service(db_path: str, source, db: Database = None, **cfg_kwargs) -> MonitorService:
    cfg_values = dict(
        database_path=Path(db_path),
        enable_desktop_notifications=False,
        quiet_hours_start="00:00",
        quiet_hours_end="00:00",
        enable_digest=True,
    )
    cfg_values.update(cfg_kwargs)
    cfg = Config(**cfg_values)
    database = db or Database(db_path)
    notifier = NotificationService(cfg, database, channels=[ConsoleChannel()])
    return MonitorService(cfg, source=source, notifier=notifier, db=database)


class FlakySource(EmailSource):
    """Fails ``fail_times`` times, then delegates to a working source."""

    name = "flaky"

    def __init__(self, inner, fail_times=2, *, retryable=True, retry_after=None):
        self.inner = inner
        self.remaining = fail_times
        self.retryable = retryable
        self.retry_after = retry_after
        self.calls = 0

    def fetch_new(self, max_results=25):
        self.calls += 1
        if self.remaining > 0:
            self.remaining -= 1
            raise EmailSourceError(
                "temporary network error",
                retryable=self.retryable,
                retry_after=self.retry_after,
            )
        return self.inner.fetch_new(max_results=max_results)

    def health(self):
        return {"source": self.name, "ok": True, "detail": "flaky"}


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_run_once_processes_all_mock_emails(self):
        service = build_service(self.db_path, MockEmailSource())
        stats = service.run_once()
        self.assertEqual(stats["fetched"], 6)
        self.assertEqual(stats["new"], 6)
        self.assertEqual(stats["errors"], 0)
        self.assertIsNotNone(service.db.get_state("last_sync"))
        service.close()

    def test_restart_does_not_reprocess(self):
        # First run persists everything.
        service = build_service(self.db_path, MockEmailSource())
        service.run_once()
        service.close()

        # New service after a "restart" with the same database: all skipped.
        service2 = build_service(self.db_path, MockEmailSource())
        stats = service2.run_once()
        self.assertEqual(stats["new"], 0)
        self.assertEqual(stats["skipped"], 6)
        service2.close()

    def test_database_shared_across_services(self):
        service = build_service(self.db_path, MockEmailSource())
        service.run_once()
        service.close()
        db = Database(self.db_path)
        self.assertEqual(db.count_emails(), 6)
        self.assertTrue(db.get_notifications())  # at least one alert recorded
        db.close()

    def test_recovers_from_transient_failures(self):
        flaky = FlakySource(MockEmailSource(), fail_times=2)
        service = build_service(self.db_path, flaky)
        waits = []
        service.run_forever(max_cycles=3, sleep_fn=waits.append)

        self.assertEqual(flaky.calls, 3)  # two failures, then success
        self.assertEqual(len(waits), 2)  # one backoff per failure
        self.assertEqual(waits[1], waits[0] * 2)  # exponential growth
        self.assertEqual(service.db.get_state("run_count"), "1")
        service.close()

        db = Database(self.db_path)
        self.assertEqual(db.count_emails(), 6)  # the successful cycle landed
        db.close()

    def test_backoff_is_capped(self):
        flaky = FlakySource(MockEmailSource(), fail_times=4)
        service = build_service(
            self.db_path, flaky, poll_interval_seconds=15, max_backoff_seconds=30
        )
        waits = []
        service.run_forever(max_cycles=4, sleep_fn=waits.append)
        self.assertEqual(len(waits), 4)
        self.assertLessEqual(max(waits), 30)
        self.assertGreaterEqual(max(waits), 30)  # reaches the ceiling
        service.close()

    def test_honours_retry_after_hint(self):
        flaky = FlakySource(MockEmailSource(), fail_times=1, retry_after=120)
        service = build_service(self.db_path, flaky, poll_interval_seconds=15)
        waits = []
        service.run_forever(max_cycles=2, sleep_fn=waits.append)
        self.assertGreaterEqual(max(waits), 120)
        service.close()

    def test_non_retryable_error_does_not_crash_loop(self):
        dead = FlakySource(MockEmailSource(), fail_times=99, retryable=False)
        service = build_service(self.db_path, dead)
        waits = []
        service.run_forever(max_cycles=2, sleep_fn=waits.append)
        self.assertEqual(len(waits), 2)
        self.assertIn("temporary network error", service.db.get_state("last_error"))
        service.close()

    def test_dashboard_settings_override_defaults(self):
        db = Database(self.db_path)
        db.set_setting("poll_interval_seconds", "60")
        db.set_setting("alert_min_priority", "urgent")
        service = build_service(self.db_path, MockEmailSource(), db=db)
        self.assertEqual(service.config.poll_interval_seconds, 60)
        self.assertEqual(service.config.alert_min_priority, "urgent")
        # The injected notifier must follow the effective config too.
        self.assertEqual(service.notifier.config.alert_min_priority, "urgent")
        service.close()

    def test_invalid_dashboard_setting_is_ignored(self):
        db = Database(self.db_path)
        db.set_setting("poll_interval_seconds", "not-a-number")
        service = build_service(self.db_path, MockEmailSource(), db=db)
        self.assertEqual(service.config.poll_interval_seconds, 300)
        service.close()

    def test_settings_saved_while_running_take_effect_without_restart(self):
        # A user changing the poll interval in the dashboard expects it to
        # apply to a running service, not only after a restart.
        service = build_service(self.db_path, MockEmailSource())
        self.assertEqual(service.config.poll_interval_seconds, 300)

        service.db.set_setting("poll_interval_seconds", "45")
        service.run_once()

        self.assertEqual(service.config.poll_interval_seconds, 45)
        self.assertIs(service.notifier.config, service.config)
        service.close()

    def test_running_loop_sleeps_for_a_settings_change_made_mid_loop(self):
        class SettingsChangingSource(EmailSource):
            name = "changing"

            def __init__(self):
                self.calls = 0
                self.db = None

            def fetch_new(self, max_results=25):
                self.calls += 1
                if self.calls == 1 and self.db is not None:
                    self.db.set_setting("poll_interval_seconds", "45")
                return []

        source = SettingsChangingSource()
        service = build_service(self.db_path, source)
        source.db = service.db

        waits = []
        service.run_forever(max_cycles=3, sleep_fn=waits.append)

        self.assertTrue(waits)
        self.assertEqual(waits[0], 300, "first cycle uses the original interval")
        self.assertEqual(waits[-1], 45, "later cycles use the new interval")
        service.close()

    def test_digest_is_sent_at_the_end_of_a_cycle(self):
        # alert_min_priority=urgent forces routine mail into the digest, and
        # digest_hour=0 makes it due immediately.
        service = build_service(
            self.db_path, MockEmailSource(), alert_min_priority="urgent", digest_hour=0
        )
        waits = []
        service.run_forever(max_cycles=1, sleep_fn=waits.append)
        titles = [n["title"] for n in service.db.get_notifications()]
        self.assertTrue(
            any("digest" in t.lower() for t in titles), msg=titles
        )
        service.close()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "cli.db")
        os.environ["DATABASE_PATH"] = self.db_path
        os.environ["USE_MOCK_SOURCE"] = "true"
        os.environ["ENABLE_DESKTOP_NOTIFICATIONS"] = "false"

    def tearDown(self):
        for key in (
            "DATABASE_PATH",
            "USE_MOCK_SOURCE",
            "ENABLE_DESKTOP_NOTIFICATIONS",
        ):
            os.environ.pop(key, None)
        self.tmp.cleanup()

    def test_mock_single_cycle_exits_zero(self):
        self.assertEqual(main(["--mock", "--once"]), 0)
        db = Database(self.db_path)
        self.assertEqual(db.count_emails(), 6)
        db.close()

    def test_fetch_failure_exits_nonzero(self):
        with mock.patch.object(
            MonitorService, "run_once", side_effect=EmailSourceError("boom")
        ):
            self.assertEqual(main(["--mock", "--once"]), 1)


class LogRotationTests(unittest.TestCase):
    """A 24/7 service must not let its log file grow without bound."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log_path = Path(self.tmp.name) / "agent.log"
        self.addCleanup(logging.getLogger().handlers.clear)

    def test_log_file_rotates_and_stays_bounded(self):
        configure_logging("INFO", str(self.log_path), max_bytes=1024, backup_count=2)
        log = logging.getLogger("rotation-test")
        for i in range(500):
            log.info("line %s %s", i, "x" * 80)
        for handler in logging.getLogger().handlers:
            handler.flush()

        backups = sorted(Path(self.tmp.name).glob("agent.log.*"))
        self.assertTrue(backups, "expected at least one rotated backup file")
        self.assertLessEqual(len(backups), 2, "backup_count must cap the old files")
        self.assertLessEqual(self.log_path.stat().st_size, 1024)


class LogConfigTests(unittest.TestCase):
    def test_defaults_are_sane(self):
        cfg = Config()
        self.assertGreaterEqual(cfg.log_max_bytes, 1024)
        self.assertGreaterEqual(cfg.log_backup_count, 0)
        cfg.validate()

    def test_invalid_values_are_rejected(self):
        with self.assertRaises(ConfigError):
            Config(log_max_bytes=10).validate()
        with self.assertRaises(ConfigError):
            Config(log_backup_count=-1).validate()

    def test_env_overrides_are_read(self):
        os.environ["LOG_MAX_BYTES"] = "2048"
        os.environ["LOG_BACKUP_COUNT"] = "5"
        self.addCleanup(
            lambda: [os.environ.pop(k, None) for k in ("LOG_MAX_BYTES", "LOG_BACKUP_COUNT")]
        )
        cfg = Config.from_env()
        self.assertEqual(cfg.log_max_bytes, 2048)
        self.assertEqual(cfg.log_backup_count, 5)


if __name__ == "__main__":
    unittest.main()
