"""Alert-storm protection and digest integrity.

A first live sweep may legally fetch up to ``GMAIL_BACKLOG_LIMIT`` (200 by
default) unread messages the moment the agent is pointed at a real inbox.
Without a cap that is one pop-up per email in a single burst: the genuinely
urgent mail gets buried, and a chat channel can be rate-limited or blocked.

These tests pin the behaviour that matters:

* a cycle never fires more than ``MAX_ALERTS_PER_CYCLE`` immediate alerts,
* the budget is spent on the most urgent (then newest) mail first,
* overflow is batched into the digest and is *never* silently dropped,
* disabling the digest disables the cap, so an alert can never be silenced,
* a second digest batch on the same day is still delivered.
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_analyzer import AnalysisResult, EmailAnalyzer  # noqa: E402
from config import Config, ConfigError  # noqa: E402
from database import Database  # noqa: E402
from email_client import EmailSource  # noqa: E402
from email_processor import build_sample_message  # noqa: E402
from notification_service import (  # noqa: E402
    DIGEST_QUEUE_STATE,
    NotificationChannel,
    NotificationService,
)
from scheduler import MonitorService  # noqa: E402

try:  # encryption at rest is optional (needs the ``cryptography`` package)
    from secure_store import generate_key  # noqa: E402

    HAS_CRYPTO = True
except Exception:  # pragma: no cover - depends on the optional dependency
    HAS_CRYPTO = False
    generate_key = None  # type: ignore[assignment]


class RecordingChannel(NotificationChannel):
    """Captures every send so tests can inspect count, order, and content."""

    name = "recording"

    def __init__(self):
        self.calls = []

    def send(self, title, body, priority):
        self.calls.append({"title": title, "body": body, "priority": priority})
        return True

    def alerts(self):
        """Immediate (per-email) alerts, excluding batched digests."""
        return [c for c in self.calls if not c["title"].startswith("Daily digest")]

    def digests(self):
        return [c for c in self.calls if c["title"].startswith("Daily digest")]


def message(mid, subject="Subject"):
    return build_sample_message(
        message_id=mid, sender="A <a@example.com>", subject=subject, body="Body",
    )


def urgent(mid, subject=None, date=None):
    return build_sample_message(
        message_id=mid,
        sender="Boss <boss@example.com>",
        subject=subject or mid,
        body="Act now. Deadline: today 5 PM.",
        date=date,
    )


def result(priority="urgent", category="Urgent"):
    return AnalysisResult(
        priority=priority, category=category, summary="Summary", suggested_action="Act"
    )


class StubSource(EmailSource):
    """Hands out a fixed list of messages exactly once."""

    name = "stub"

    def __init__(self, messages):
        self.messages = list(messages)

    def fetch_new(self, max_results=None):
        out, self.messages = self.messages, []
        return out


class PriorityStubAnalyzer:
    """Assigns a priority straight from the subject prefix ``p|subject``.

    Deterministic, so a test can dictate which messages deserve the alert
    budget without depending on the rules engine's keyword tables.
    """

    def __init__(self, config: Config):
        self._real = EmailAnalyzer(config)

    def analyze(self, message):
        priority = (message.subject.split("|", 1)[0] or "normal").strip().lower()
        if priority not in ("urgent", "important", "normal"):
            priority = "normal"
        category = {"urgent": "Urgent", "important": "Important"}.get(
            priority, "Normal"
        )
        return AnalysisResult(
            priority=priority, category=category, summary="s", suggested_action="a"
        )

    def to_record(self, message, result):
        return self._real.to_record(message, result)


class BurstTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "burst.db"
        self._services = []

    def tearDown(self):
        # Windows keeps an exclusive lock on the SQLite file; close first.
        for service in self._services:
            try:
                service.close()
            except Exception:
                pass
        self.tmp.cleanup()

    def config(self, **kwargs):
        base = dict(
            database_path=self.db_path,
            enable_desktop_notifications=False,
            enable_telegram=False,
            quiet_hours_start="00:00",
            quiet_hours_end="00:00",  # disables quiet hours
            alert_min_priority="important",
            enable_digest=True,
            digest_max_items=10,
        )
        base.update(kwargs)
        return Config(**base)

    def service(self, channel, source=None, analyzer=None, **cfg_kwargs):
        cfg = self.config(**cfg_kwargs)
        db = Database(cfg.database_path, cipher=cfg.build_cipher())
        notifier = NotificationService(cfg, db, channels=[channel])
        service = MonitorService(
            cfg,
            source=source or StubSource([]),
            analyzer=analyzer,
            notifier=notifier,
            db=db,
        )
        self._services.append(service)
        return service


class ThresholdStormTests(BurstTestCase):
    """The scheduler must not turn a backlog into a wall of pop-ups."""

    def test_first_sweep_of_a_large_backlog_is_capped(self):
        channel = RecordingChannel()
        source = StubSource([urgent(f"mail-{i}") for i in range(40)])
        # Keep the digest open so the full overflow is visible as "deferred".
        service = self.service(
            channel, source, max_alerts_per_cycle=5, digest_max_items=500
        )

        stats = service.run_once()

        self.assertEqual(stats["fetched"], 40)
        self.assertEqual(stats["new"], 40)
        self.assertEqual(len(channel.alerts()), 5, "cap must bound the burst")
        self.assertEqual(stats["notified"], 5)
        self.assertEqual(stats["deferred"], 35)
        self.assertEqual(stats["errors"], 0)

    def test_overflow_is_batched_into_the_digest_not_dropped(self):
        channel = RecordingChannel()
        source = StubSource([urgent(f"mail-{i}") for i in range(40)])
        # A large digest batch keeps everything queued until we flush manually.
        service = self.service(
            channel, source, max_alerts_per_cycle=5, digest_max_items=500
        )

        service.run_once()
        self.assertEqual(service.notifier.digest_queue_size, 35)

        self.assertEqual(service.notifier.flush_digest(), "sent")
        self.assertEqual(service.notifier.digest_queue_size, 0)
        body = channel.digests()[0]["body"]
        for i in range(5, 40):
            self.assertIn(f"mail-{i}", body, "deferred mail must still be reported")

    def test_budget_goes_to_urgent_mail_before_merely_newer_mail(self):
        channel = RecordingChannel()
        source = StubSource([
            urgent("u-old", subject="urgent|u-old", date="2026-10-01T00:00:00+00:00"),
            urgent("u-new", subject="urgent|u-new", date="2026-10-20T00:00:00+00:00"),
            urgent(
                "i-new", subject="important|i-new", date="2026-10-20T01:00:00+00:00"
            ),
        ])
        service = self.service(
            channel,
            source,
            analyzer=PriorityStubAnalyzer(self.config()),
            max_alerts_per_cycle=2,
        )
        service.run_once()

        titles = [a["title"] for a in channel.alerts()]
        self.assertEqual(len(titles), 2)
        self.assertIn("u-new", titles[0], "newest urgent mail wins the budget")
        self.assertIn("u-old", titles[1])
        # The important-but-less-severe email is batched, not alerted.
        self.assertNotIn("i-new", " ".join(titles))

    def test_zero_means_no_cap(self):
        channel = RecordingChannel()
        source = StubSource([urgent(f"mail-{i}") for i in range(12)])
        service = self.service(channel, source, max_alerts_per_cycle=0)

        stats = service.run_once()

        self.assertEqual(len(channel.alerts()), 12)
        self.assertEqual(stats["deferred"], 0)

    def test_without_a_digest_the_cap_is_not_applied(self):
        # Deferring with no digest would silently swallow the alert, so the
        # cap must stand down instead.
        channel = RecordingChannel()
        source = StubSource([urgent(f"mail-{i}") for i in range(5)])
        service = self.service(
            channel, source, enable_digest=False, max_alerts_per_cycle=2
        )

        stats = service.run_once()

        self.assertEqual(len(channel.alerts()), 5, "no alert may be dropped")
        self.assertEqual(stats["deferred"], 0)

    def test_a_second_cycle_does_not_re_alert(self):
        channel = RecordingChannel()
        first = StubSource([urgent(f"mail-{i}") for i in range(6)])
        service = self.service(channel, first, max_alerts_per_cycle=2)
        service.run_once()
        alerted = len(channel.alerts())

        # Replay the same messages: dedup must silence all of them.
        service.source = StubSource([urgent(f"mail-{i}") for i in range(6)])
        stats = service.run_once()

        self.assertEqual(len(channel.alerts()), alerted)
        self.assertEqual(stats["new"], 0)
        self.assertEqual(stats["skipped"], 6)


class DigestIntegrityTests(BurstTestCase):
    """A digest batch may never be discarded as a same-day duplicate."""

    def test_second_digest_batch_same_day_is_delivered(self):
        channel = RecordingChannel()
        service = self.service(channel, digest_max_items=2)
        svc = service.notifier
        now = datetime(2026, 10, 20, 12, 0)

        for i in range(4):
            svc.notify_email(
                message(f"r{i}", subject=f"routine-{i}"),
                result(priority="normal", category="Normal"),
                now=now,
            )

        self.assertEqual(len(channel.digests()), 2, "both batches must be sent")
        bodies = " ".join(d["body"] for d in channel.digests())
        for i in range(4):
            self.assertIn(f"routine-{i}", bodies)

    def test_failed_digest_keeps_its_items_for_retry(self):
        class BrokenChannel(RecordingChannel):
            name = "broken"

            def __init__(self):
                super().__init__()
                self.fail = True

            def send(self, title, body, priority):
                if self.fail:
                    return False
                return super().send(title, body, priority)

        channel = BrokenChannel()
        service = self.service(channel, digest_max_items=10)
        svc = service.notifier
        svc.notify_email(
            message("r0", subject="routine-0"),
            result(priority="normal", category="Normal"),
        )

        self.assertEqual(svc.flush_digest(), "failed")
        self.assertEqual(svc.digest_queue_size, 1, "unsent items must stay queued")

        channel.fail = False
        self.assertEqual(svc.flush_digest(), "sent")
        self.assertEqual(svc.digest_queue_size, 0)
        self.assertIn("routine-0", channel.digests()[0]["body"])


class DigestDurabilityTests(BurstTestCase):
    """Queued-but-unsent mail must survive a reboot, not vanish."""

    def test_pending_digest_items_survive_a_restart(self):
        channel = RecordingChannel()
        source = StubSource([urgent(f"mail-{i}") for i in range(6)])
        service = self.service(
            channel, source, max_alerts_per_cycle=1, digest_max_items=500
        )
        service.run_once()
        self.assertEqual(service.notifier.digest_queue_size, 5)
        service.close()

        # Reboot: a brand-new service over the same database, with no new mail.
        channel2 = RecordingChannel()
        restarted = self.service(channel2)
        self.assertEqual(
            restarted.notifier.digest_queue_size, 5, "queue must be recovered"
        )

        self.assertEqual(restarted.notifier.flush_digest(), "sent")
        body = channel2.digests()[0]["body"]
        for i in range(1, 6):
            self.assertIn(f"mail-{i}", body)

    def test_persisted_queue_stores_ids_not_content(self):
        # The state table is plaintext even when encryption at rest is on, so
        # email content must never be written into it.
        channel = RecordingChannel()
        source = StubSource([
            urgent(f"mid-{i}", subject=f"Secret subject {i}") for i in range(3)
        ])
        service = self.service(
            channel, source, max_alerts_per_cycle=1, digest_max_items=500
        )
        service.run_once()

        raw = service.db.get_state(DIGEST_QUEUE_STATE) or ""
        self.assertIn("mid-2", raw)
        self.assertNotIn("Secret subject", raw)

    def test_corrupt_persisted_queue_is_ignored(self):
        service = self.service(RecordingChannel())
        service.db.set_state(DIGEST_QUEUE_STATE, "{not json")
        self.assertEqual(service.notifier.restore_pending(), 0)
        self.assertEqual(service.notifier.digest_queue_size, 0)

    def test_disabling_the_digest_drops_pending_items_explicitly(self):
        service = self.service(RecordingChannel(), enable_digest=False)
        service.db.set_state(DIGEST_QUEUE_STATE, '["mid-1"]')
        self.assertEqual(service.notifier.restore_pending(), 0)
        self.assertEqual(service.db.get_state(DIGEST_QUEUE_STATE), "[]")

    @unittest.skipUnless(HAS_CRYPTO, "cryptography is not installed")
    def test_encrypted_restart_recovers_pending_digest_without_plaintext(self):
        key = generate_key()
        channel = RecordingChannel()
        source = StubSource([
            urgent(f"mid-{i}", subject=f"Secret subject {i}") for i in range(4)
        ])
        service = self.service(
            channel,
            source,
            max_alerts_per_cycle=1,
            digest_max_items=500,
            encrypt_at_rest=True,
            encryption_key=key,
        )
        service.run_once()
        self.assertEqual(service.notifier.digest_queue_size, 3)
        service.close()

        # The queue must not have leaked subjects into the (plaintext) state.
        for path in Path(self.tmp.name).glob("burst.db*"):
            self.assertNotIn(
                b"Secret subject", path.read_bytes(), msg=f"plaintext in {path.name}"
            )

        channel2 = RecordingChannel()
        restarted = self.service(
            channel2, encrypt_at_rest=True, encryption_key=key
        )
        self.assertEqual(restarted.notifier.digest_queue_size, 3)
        self.assertEqual(restarted.notifier.flush_digest(), "sent")
        self.assertIn("Secret subject 3", channel2.digests()[0]["body"])


class AlertBudgetConfigTests(unittest.TestCase):
    """The cap itself: sane default, opt-out, and no silent nonsense values."""

    def setUp(self):
        self._saved = os.environ.pop("MAX_ALERTS_PER_CYCLE", None)

    def tearDown(self):
        os.environ.pop("MAX_ALERTS_PER_CYCLE", None)
        if self._saved is not None:
            os.environ["MAX_ALERTS_PER_CYCLE"] = self._saved

    def test_default_bounds_a_burst(self):
        cfg = Config()
        cfg.validate()
        self.assertEqual(cfg.max_alerts_per_cycle, 15)

    def test_env_override_is_read(self):
        os.environ["MAX_ALERTS_PER_CYCLE"] = "3"
        self.assertEqual(Config.from_env().max_alerts_per_cycle, 3)

    def test_zero_disables_the_cap(self):
        os.environ["MAX_ALERTS_PER_CYCLE"] = "0"
        cfg = Config.from_env()
        cfg.validate()
        self.assertEqual(cfg.max_alerts_per_cycle, 0)

    def test_negative_is_rejected(self):
        with self.assertRaises(ConfigError):
            Config(max_alerts_per_cycle=-1).validate()


if __name__ == "__main__":
    unittest.main()
