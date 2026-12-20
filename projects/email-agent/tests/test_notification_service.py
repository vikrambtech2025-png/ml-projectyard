"""Notification policy: thresholds, quiet hours, deduplication, digests."""

import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_analyzer import AnalysisResult  # noqa: E402
from config import Config  # noqa: E402
from database import Database  # noqa: E402
from email_processor import build_sample_message  # noqa: E402
from notification_service import ConsoleChannel, NotificationService  # noqa: E402


def make_service(**cfg_kwargs) -> NotificationService:
    base = dict(
        enable_desktop_notifications=False,
        enable_telegram=False,
        quiet_hours_start="00:00",
        quiet_hours_end="00:00",  # disables quiet hours
        alert_min_priority="important",
        enable_digest=True,
    )
    base.update(cfg_kwargs)
    cfg = Config(**base)
    db = Database(":memory:")
    return NotificationService(cfg, db, channels=[ConsoleChannel()])


def msg(mid="m1"):
    return build_sample_message(
        message_id=mid, sender="A <a@x.com>", subject="Subject", body="Body",
    )


def result(priority="urgent", category="Urgent", **kw):
    return AnalysisResult(priority=priority, category=category,
                          summary="Summary", suggested_action="Act", **kw)


class PolicyTests(unittest.TestCase):
    def test_urgent_sends_once_then_dedups(self):
        svc = make_service()
        self.assertEqual(svc.notify_email(msg(), result()), "sent")
        # Same email again -> must not alert twice.
        self.assertEqual(svc.notify_email(msg(), result()), "skipped_duplicate")

    def test_below_threshold_queues_digest(self):
        svc = make_service(alert_min_priority="urgent")
        status = svc.notify_email(msg(), result(priority="normal", category="Normal"))
        self.assertEqual(status, "queued_digest")
        self.assertEqual(svc.digest_queue_size, 1)

    def test_quiet_hours_suppress_non_urgent(self):
        svc = make_service(quiet_hours_start="00:00", quiet_hours_end="23:59")
        noon = datetime(2026, 10, 19, 12, 0)
        self.assertTrue(svc.in_quiet_hours(noon))
        self.assertEqual(
            svc.notify_email(
                msg(), result(priority="important", category="Important"), now=noon
            ),
            "suppressed_quiet",
        )
        # Urgent always breaks through quiet hours.
        self.assertEqual(
            svc.notify_email(msg("m2"), result(priority="urgent"), now=noon), "sent"
        )

    def test_quiet_hours_wrap_midnight(self):
        svc = make_service(quiet_hours_start="22:00", quiet_hours_end="07:00")
        self.assertTrue(svc.in_quiet_hours(datetime(2026, 10, 19, 23, 30)))
        self.assertTrue(svc.in_quiet_hours(datetime(2026, 10, 19, 6, 0)))
        self.assertFalse(svc.in_quiet_hours(datetime(2026, 10, 19, 12, 0)))

    def test_digest_flush(self):
        svc = make_service()
        for i in range(3):
            svc.notify_email(
                msg(f"m{i}"), result(priority="normal", category="Normal")
            )
        self.assertEqual(svc.digest_queue_size, 3)
        self.assertEqual(svc.flush_digest(), "sent")
        self.assertEqual(svc.digest_queue_size, 0)

    def test_auto_flush_when_batch_is_full(self):
        svc = make_service(digest_max_items=2)
        self.assertEqual(
            svc.notify_email(msg("a"), result(priority="normal", category="Normal")),
            "queued_digest",
        )
        self.assertEqual(
            svc.notify_email(msg("b"), result(priority="normal", category="Normal")),
            "digest_sent",
        )
        self.assertEqual(svc.digest_queue_size, 0)

    def test_maybe_flush_digest_empty(self):
        svc = make_service()
        self.assertEqual(svc.maybe_flush_digest(), "empty")

    def test_maybe_flush_digest_not_due_before_hour(self):
        svc = make_service(digest_hour=20)
        svc.notify_email(msg("a"), result(priority="normal", category="Normal"))
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 10, 0)), "not_due"
        )
        self.assertEqual(svc.digest_queue_size, 1)

    def test_maybe_flush_digest_sends_when_due_and_marks_day(self):
        svc = make_service(digest_hour=8)
        svc.notify_email(msg("a"), result(priority="normal", category="Normal"))
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 9, 0)), "sent"
        )
        self.assertEqual(svc.digest_queue_size, 0)
        self.assertEqual(svc.db.get_state("last_digest_date"), "2026-10-19")
        # A second batch the same day waits rather than spamming.
        svc.notify_email(msg("b"), result(priority="normal", category="Normal"))
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 21, 0)),
            "already_sent_today",
        )

    def test_maybe_flush_digest_defers_during_quiet_hours(self):
        svc = make_service(
            digest_hour=0, quiet_hours_start="22:00", quiet_hours_end="07:00"
        )
        svc.notify_email(
            msg("a"),
            result(priority="normal", category="Normal"),
            now=datetime(2026, 10, 19, 12, 0),
        )
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 23, 0)), "deferred_quiet"
        )

    def test_digest_hour_inside_quiet_hours_still_delivers(self):
        # Regression (bug #23): with the default 22:00-07:00 quiet window a
        # DIGEST_HOUR of 22 or 23 could never fire. Every attempt at the
        # scheduled hour deferred as "deferred_quiet", and every hour after
        # quiet ended read "not_due" (7..21 < 22) until the next attempt
        # landed inside quiet hours again - so routine mail sat queued
        # indefinitely unless the batch happened to fill up on its own.
        svc = make_service(
            digest_hour=23, quiet_hours_start="22:00", quiet_hours_end="07:00"
        )
        svc.notify_email(
            msg("night"),
            result(priority="normal", category="Normal"),
            now=datetime(2026, 10, 19, 22, 30),
        )
        # The scheduled moment is still quiet: deferred, not lost.
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 23, 0)), "deferred_quiet"
        )
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 20, 6, 59)), "deferred_quiet"
        )
        # Quiet ends at 07:00: the digest must go out then (was "not_due").
        self.assertEqual(svc.maybe_flush_digest(datetime(2026, 10, 20, 7, 0)), "sent")
        self.assertEqual(svc.digest_queue_size, 0)
        # Still only one digest per day: a second batch queues and waits.
        svc.notify_email(
            msg("later"),
            result(priority="normal", category="Normal"),
            now=datetime(2026, 10, 20, 7, 1),
        )
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 20, 7, 5)), "already_sent_today"
        )

    def test_digest_hour_before_quiet_end_shifts_to_quiet_end(self):
        # 06:00 sits inside the quiet window; the digest cannot be delivered
        # there, so it is due at the first non-quiet moment instead.
        svc = make_service(
            digest_hour=6, quiet_hours_start="22:00", quiet_hours_end="07:00"
        )
        svc.notify_email(msg("n"), result(priority="normal", category="Normal"))
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 20, 6, 30)), "deferred_quiet"
        )
        self.assertEqual(svc.maybe_flush_digest(datetime(2026, 10, 20, 7, 0)), "sent")

    def test_digest_hour_outside_quiet_hours_is_not_shifted(self):
        # A 20:00 digest with a 22:00-07:00 quiet window is untouched: still
        # not due in the morning, still due in the evening.
        svc = make_service(
            digest_hour=20, quiet_hours_start="22:00", quiet_hours_end="07:00"
        )
        svc.notify_email(msg("d"), result(priority="normal", category="Normal"))
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 10, 0)), "not_due"
        )
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 20, 30)), "sent"
        )

    def test_disabling_the_digest_stops_a_queued_batch_from_firing(self):
        # Regression (bug #24): enable_digest was checked when queueing and
        # when restoring after a restart, but never when flushing. Turning
        # the digest off from the dashboard Settings tab therefore left an
        # already-queued batch free to fire at the next due moment - while a
        # restart at that same instant would have discarded it
        # (restore_pending warns and clears). One setting must not depend on
        # whether the process happened to restart.
        svc = make_service(digest_hour=20)
        svc.notify_email(msg("a"), result(priority="normal", category="Normal"))
        self.assertEqual(svc.digest_queue_size, 1)

        svc.config.enable_digest = False  # as a live dashboard save does
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 21, 0)), "disabled"
        )
        self.assertEqual(svc.digest_queue_size, 1, "queued mail is kept, not dropped")

        # Re-enabling resumes the queue instead of losing it.
        svc.config.enable_digest = True
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 21, 1)), "sent"
        )
        self.assertEqual(svc.digest_queue_size, 0)

    def test_disabled_digest_with_an_empty_queue_still_reads_empty(self):
        # The disable gate must not mask the ordinary "nothing to send"
        # answer that the loop logs against every cycle.
        svc = make_service(enable_digest=False)
        self.assertEqual(svc.maybe_flush_digest(datetime(2026, 10, 19, 21, 0)), "empty")

    def test_a_full_batch_flushes_as_soon_as_quiet_hours_end(self):
        # Regression (bug #26): DIGEST_MAX_ITEMS means "flush once it holds
        # this many", but the full-batch trigger lived only in _queue_digest,
        # at the instant the Nth item was queued. A batch that filled up
        # *during quiet hours* lost that trigger, and maybe_flush_digest only
        # knew about the digest hour - so a full batch could sit until 20:00
        # that evening unless new mail happened to arrive. Fullness is its
        # own due condition; only quiet hours may hold it.
        svc = make_service(
            digest_hour=20,
            digest_max_items=2,
            quiet_hours_start="22:00",
            quiet_hours_end="07:00",
        )
        night = datetime(2026, 10, 19, 23, 0)
        svc.notify_email(
            msg("a"), result(priority="normal", category="Normal"), now=night
        )
        svc.notify_email(
            msg("b"), result(priority="normal", category="Normal"), now=night
        )
        self.assertEqual(svc.digest_queue_size, 2, "quiet hours defer the auto-flush")

        # Quiet hours outrank even a full batch.
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 19, 23, 30)), "deferred_quiet"
        )
        # The first cycle after quiet hours must deliver it, not wait for 20:00.
        self.assertEqual(
            svc.maybe_flush_digest(datetime(2026, 10, 20, 7, 5)), "sent"
        )
        self.assertEqual(svc.digest_queue_size, 0)

    def test_a_full_batch_is_not_blocked_by_the_once_a_day_marker(self):
        # The daily marker governs the *scheduled* digest-hour send only; a
        # full batch is due in its own right, exactly like the auto-flush in
        # _queue_digest, which the marker has never gated.
        svc = make_service(
            digest_hour=8,
            digest_max_items=2,
            quiet_hours_start="13:00",
            quiet_hours_end="15:00",
        )

        def at(hour, minute):
            return datetime(2026, 10, 19, hour, minute)

        # The scheduled digest goes out in the morning and sets the marker.
        svc.notify_email(
            msg("a"), result(priority="normal", category="Normal"), now=at(9, 0)
        )
        self.assertEqual(svc.maybe_flush_digest(at(9, 5)), "sent")
        # Mail during the afternoon quiet window fills the batch; quiet defers it.
        svc.notify_email(
            msg("b"), result(priority="normal", category="Normal"), now=at(13, 30)
        )
        svc.notify_email(
            msg("c"), result(priority="normal", category="Normal"), now=at(13, 31)
        )
        self.assertEqual(svc.digest_queue_size, 2)
        self.assertEqual(svc.maybe_flush_digest(at(13, 45)), "deferred_quiet")
        # Once quiet ends, the full batch is due regardless of the marker.
        self.assertEqual(svc.maybe_flush_digest(at(15, 5)), "sent")

    def test_quiet_hours_is_deterministic_not_wall_clock(self):
        # Regression: this used to depend on the real time of day and failed
        # when the clock happened to be exactly at quiet_hours_end.
        svc = make_service(quiet_hours_start="22:00", quiet_hours_end="07:00")
        just_before_end = datetime(2026, 10, 19, 6, 59)
        just_after_end = datetime(2026, 10, 19, 7, 0)
        self.assertTrue(svc.in_quiet_hours(just_before_end))
        self.assertFalse(svc.in_quiet_hours(just_after_end))
        self.assertEqual(
            svc.notify_email(
                msg("q1"),
                result(priority="important", category="Important"),
                now=just_before_end,
            ),
            "suppressed_quiet",
        )
        self.assertEqual(
            svc.notify_email(
                msg("q2"),
                result(priority="important", category="Important"),
                now=just_after_end,
            ),
            "sent",
        )

    def test_format_includes_required_fields(self):
        title, body = NotificationService.format_email(
            msg(), result(priority="urgent", deadlines=["2026-11-01"],
                          phishing_flags=["credential_request"])
        )
        self.assertIn("URGENT", title)
        self.assertIn("From:", body)
        self.assertIn("Summary:", body)
        self.assertIn("Suggested action:", body)

    def test_format_names_attachments_without_downloading_them(self):
        from email_processor import EmailMessage

        m = EmailMessage(
            message_id="att-1",
            sender="Billing <billing@x.com>",
            subject="Invoice #INV-2",
            has_attachments=True,
            attachment_names=["invoice.pdf", "policy.pdf", "terms.pdf", "a.pdf"],
        )
        _, body = NotificationService.format_email(m, result(priority="important"))
        self.assertIn("Attachments: 4", body)
        self.assertIn("invoice.pdf", body)
        self.assertIn("+1 more", body)
        # The alert states explicitly that nothing was fetched.
        self.assertIn("not downloaded", body)

    def test_format_omits_attachment_line_when_there_are_none(self):
        _, body = NotificationService.format_email(msg(), result())
        self.assertNotIn("Attachments:", body)


class ChannelRobustnessTests(unittest.TestCase):
    def test_console_channel_handles_unencodable_unicode(self):
        import io

        stream = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        ch = ConsoleChannel()
        original = sys.stdout
        sys.stdout = stream
        try:
            # A phishing body contains U+26A0, which cp1252 cannot encode.
            self.assertTrue(ch.send("Alert ⚠", "Security: credential_request ⚠", "urgent"))
            stream.flush()
        finally:
            sys.stdout = original

    def test_one_broken_channel_does_not_block_the_rest(self):
        class ExplodingChannel(ConsoleChannel):
            name = "exploding"

            def send(self, title, body, priority):
                raise RuntimeError("simulated channel crash")

        svc = make_service()
        svc.channels = [ExplodingChannel(), ConsoleChannel()]
        status = svc.notify_email(msg("robust"), result(priority="urgent"))
        self.assertEqual(status, "sent")  # the console channel still delivered

    def test_failed_channel_is_recorded_but_processing_continues(self):
        class ExplodingChannel(ConsoleChannel):
            name = "exploding"

            def send(self, title, body, priority):
                raise RuntimeError("boom")

        svc = make_service()
        svc.channels = [ExplodingChannel()]
        status = svc.notify_email(msg("onlybad"), result(priority="urgent"))
        self.assertEqual(status, "failed")
        statuses = {n["channel"]: n["status"] for n in svc.db.get_notifications()}
        self.assertEqual(statuses.get("exploding"), "failed")


if __name__ == "__main__":
    unittest.main()
