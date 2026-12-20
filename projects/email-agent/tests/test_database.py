"""SQLite persistence: processed state, notifications, and key/value state."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import Database, EmailRecord  # noqa: E402


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")

    def tearDown(self):
        self.db.close()

    def test_save_and_fetch_email(self):
        rec = EmailRecord(
            message_id="m1", sender="A <a@x.com>", subject="Subject",
            category="Important", priority="important", summary="Sum",
            action_items=["do it"], deadlines=["2026-11-01"],
            phishing_flags=[],
        )
        self.db.save_email(rec)
        self.assertTrue(self.db.is_processed("m1"))
        self.assertFalse(self.db.is_processed("nope"))
        got = self.db.get_email("m1")
        self.assertIsNotNone(got)
        self.assertEqual(got.subject, "Subject")
        self.assertEqual(got.action_items, ["do it"])
        self.assertEqual(got.deadlines, ["2026-11-01"])
        self.assertEqual(self.db.count_emails(), 1)

    def test_filters(self):
        self.db.save_email(EmailRecord(message_id="a", category="Urgent", priority="urgent"))
        self.db.save_email(EmailRecord(message_id="b", category="Normal", priority="normal"))
        self.assertEqual(len(self.db.get_emails(category="Urgent")), 1)
        self.assertEqual(len(self.db.get_emails(priority="normal")), 1)
        self.assertEqual(len(self.db.get_emails(search="Urgent")), 0)
        self.assertEqual(len(self.db.get_emails()), 2)

    def test_notification_dedup(self):
        self.assertFalse(self.db.notification_exists("k1"))
        self.db.add_notification(channel="console", title="T", dedup_key="k1")
        self.assertTrue(self.db.notification_exists("k1"))
        # A second insert with the same dedup key must not create a new row.
        self.db.add_notification(channel="console", title="T2", dedup_key="k1")
        self.assertEqual(len(self.db.get_notifications()), 1)

    def test_state_roundtrip(self):
        self.db.set_state("last_sync", "2026-10-19T09:00:00+00:00")
        self.assertEqual(
            self.db.get_state("last_sync"), "2026-10-19T09:00:00+00:00"
        )
        self.assertIsNone(self.db.get_state("missing"))
        self.assertEqual(self.db.get_state("missing", "d"), "d")

    def test_settings_roundtrip(self):
        self.db.set_setting("poll_interval_seconds", "300")
        self.assertEqual(self.db.get_setting("poll_interval_seconds"), "300")
        self.assertEqual(self.db.get_all_settings()["poll_interval_seconds"], "300")


if __name__ == "__main__":
    unittest.main()
