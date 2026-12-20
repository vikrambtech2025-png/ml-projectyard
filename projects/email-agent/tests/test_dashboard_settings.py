"""Dashboard-editable settings: validation, application, and live effect.

The dashboard can change a safe subset of configuration (polling interval,
alert threshold, quiet hours, digest policy, alert-storm cap). These tests pin
the contract:

  * validation lives in one place (``config.apply_dashboard_settings``),
  * an invalid value is ignored with a warning instead of silently applied,
  * one bad value cannot discard the other saved overrides,
  * a saved value reaches the *running* monitor without a restart,
  * the original config object is never mutated in place.
"""

import importlib.util
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import Config, apply_dashboard_settings  # noqa: E402
from database import Database  # noqa: E402
from email_client import MockEmailSource  # noqa: E402
from notification_service import ConsoleChannel, NotificationService  # noqa: E402
from scheduler import MonitorService  # noqa: E402

HAS_STREAMLIT = importlib.util.find_spec("streamlit") is not None


def make_config(**kwargs) -> Config:
    values = dict(
        enable_desktop_notifications=False,
        quiet_hours_start="00:00",
        quiet_hours_end="00:00",
        enable_digest=True,
    )
    values.update(kwargs)
    return Config(**values)


class ApplyDashboardSettingsTests(unittest.TestCase):
    """Pure overlay logic, no database required."""

    def test_no_settings_returns_the_same_config(self):
        cfg = make_config()
        result, applied, warnings = apply_dashboard_settings(cfg, {})
        self.assertIs(result, cfg)
        self.assertEqual(applied, [])
        self.assertEqual(warnings, [])

    def test_valid_values_are_applied_and_reported(self):
        cfg = make_config()
        result, applied, warnings = apply_dashboard_settings(
            cfg,
            {
                "poll_interval_seconds": "60",
                "alert_min_priority": "urgent",
                "quiet_hours_start": "21:30",
                "quiet_hours_end": "06:15",
                "enable_digest": "false",
                "digest_hour": "7",
                "digest_max_items": "25",
                "max_alerts_per_cycle": "0",
            },
        )
        self.assertEqual(warnings, [])
        self.assertEqual(result.poll_interval_seconds, 60)
        self.assertEqual(result.alert_min_priority, "urgent")
        self.assertEqual(result.quiet_hours_start, "21:30")
        self.assertEqual(result.quiet_hours_end, "06:15")
        self.assertFalse(result.enable_digest)
        self.assertEqual(result.digest_hour, 7)
        self.assertEqual(result.digest_max_items, 25)
        self.assertEqual(result.max_alerts_per_cycle, 0)
        self.assertEqual(len(applied), 8, applied)
        # The caller's config must be left untouched (no in-place mutation).
        self.assertEqual(cfg.poll_interval_seconds, 300)
        self.assertEqual(cfg.quiet_hours_start, "00:00")

    def test_unchanged_values_are_not_reported(self):
        cfg = make_config(poll_interval_seconds=300)
        _result, applied, warnings = apply_dashboard_settings(
            cfg, {"poll_interval_seconds": "300"}
        )
        self.assertEqual(applied, [])
        self.assertEqual(warnings, [])

    def test_one_invalid_value_does_not_discard_the_others(self):
        cfg = make_config()
        result, applied, warnings = apply_dashboard_settings(
            cfg,
            {"poll_interval_seconds": "not-a-number", "digest_hour": "9"},
        )
        self.assertEqual(result.digest_hour, 9)
        self.assertEqual(result.poll_interval_seconds, 300)
        self.assertEqual(len(applied), 1)
        self.assertEqual(len(warnings), 1)
        self.assertIn("poll_interval_seconds", warnings[0])

    def test_out_of_range_values_are_rejected(self):
        cases = {
            "poll_interval_seconds": "5",       # below the quota-safe minimum
            "alert_min_priority": "normal",     # below the supported set
            "quiet_hours_start": "25:00",       # not a real clock time
            "quiet_hours_end": "07:60",         # minutes out of range
            "digest_hour": "24",                # past the end of the day
            "digest_max_items": "0",            # empties the batch contract
            "max_alerts_per_cycle": "-1",       # negative budget
        }
        for key, value in cases.items():
            with self.subTest(key=key):
                cfg = make_config()
                result, applied, warnings = apply_dashboard_settings(
                    cfg, {key: value}
                )
                self.assertIs(result, cfg, f"{key} should have been ignored")
                self.assertEqual(applied, [])
                self.assertEqual(len(warnings), 1, warnings)

    def test_unknown_keys_are_ignored(self):
        cfg = make_config()
        result, applied, warnings = apply_dashboard_settings(
            cfg, {"totally_unknown": "1", "llm_provider": "openai"}
        )
        self.assertIs(result, cfg)
        self.assertEqual(applied, [])
        self.assertEqual(warnings, [])

    def test_cross_field_conflict_keeps_the_previous_config(self):
        # poll interval above max backoff is invalid *in combination*; per-value
        # parsing cannot see that, so the whole candidate must be rejected.
        cfg = make_config(poll_interval_seconds=300, max_backoff_seconds=1800)
        result, applied, warnings = apply_dashboard_settings(
            cfg, {"poll_interval_seconds": "3600"}
        )
        self.assertIs(result, cfg)
        self.assertEqual(applied, [])
        self.assertEqual(result.poll_interval_seconds, 300)
        self.assertTrue(warnings)

    def test_empty_string_is_treated_as_unset(self):
        cfg = make_config()
        result, applied, warnings = apply_dashboard_settings(
            cfg, {"poll_interval_seconds": ""}
        )
        self.assertIs(result, cfg)
        self.assertEqual(applied, [])
        self.assertEqual(warnings, [])

    def test_boolean_spellings(self):
        for raw, expected in (("true", True), ("0", False), ("off", False),
                              ("yes", True)):
            with self.subTest(raw=raw):
                cfg = make_config(enable_digest=not expected)
                result, _applied, warnings = apply_dashboard_settings(
                    cfg, {"enable_digest": raw}
                )
                self.assertEqual(warnings, [])
                self.assertIs(result.enable_digest, expected)


class SchedulerAppliesSettingsTests(unittest.TestCase):
    """A saved setting must reach the live service without a restart."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "settings.db")

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, db: Database = None, **kwargs) -> MonitorService:
        cfg = make_config(database_path=Path(self.db_path), **kwargs)
        database = db or Database(self.db_path)
        notifier = NotificationService(cfg, database, channels=[ConsoleChannel()])
        return MonitorService(
            cfg, source=MockEmailSource(), notifier=notifier, db=database
        )

    def test_quiet_hours_saved_in_dashboard_reach_the_notifier(self):
        db = Database(self.db_path)
        db.set_setting("quiet_hours_start", "09:00")
        db.set_setting("quiet_hours_end", "17:00")

        service = self.build(db=db)

        self.assertEqual(service.config.quiet_hours_start, "09:00")
        self.assertEqual(service.config.quiet_hours_end, "17:00")
        self.assertIs(service.notifier.config, service.config)
        self.assertTrue(service.notifier.in_quiet_hours(datetime(2026, 10, 20, 12, 0)))
        self.assertFalse(service.notifier.in_quiet_hours(datetime(2026, 10, 20, 20, 0)))
        service.close()

    def test_digest_and_alert_cap_settings_are_applied(self):
        db = Database(self.db_path)
        db.set_setting("digest_hour", "6")
        db.set_setting("digest_max_items", "30")
        db.set_setting("max_alerts_per_cycle", "3")
        db.set_setting("enable_digest", "false")

        service = self.build(db=db)

        self.assertEqual(service.config.digest_hour, 6)
        self.assertEqual(service.config.digest_max_items, 30)
        self.assertEqual(service.config.max_alerts_per_cycle, 3)
        self.assertFalse(service.config.enable_digest)
        service.close()

    def test_mixed_valid_and_invalid_settings_apply_the_valid_ones(self):
        db = Database(self.db_path)
        db.set_setting("alert_min_priority", "urgent")
        db.set_setting("digest_hour", "99")

        service = self.build(db=db)

        self.assertEqual(service.config.alert_min_priority, "urgent")
        self.assertEqual(service.config.digest_hour, 20)  # default kept
        service.close()

    def test_settings_saved_while_running_take_effect_next_cycle(self):
        service = self.build()
        self.assertEqual(service.config.quiet_hours_start, "00:00")

        service.db.set_setting("quiet_hours_start", "22:00")
        service.db.set_setting("quiet_hours_end", "07:00")
        service.run_once()

        self.assertEqual(service.config.quiet_hours_start, "22:00")
        self.assertIs(service.notifier.config, service.config)
        self.assertTrue(
            service.notifier.in_quiet_hours(datetime(2026, 10, 20, 23, 0))
        )
        service.close()


@unittest.skipUnless(HAS_STREAMLIT, "streamlit is not installed")
class SettingsTabTests(unittest.TestCase):
    """The Settings tab must expose the controls and persist what is saved."""

    def test_settings_tab_offers_all_controls_and_saves_them(self):
        import os

        from streamlit.testing.v1 import AppTest

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = str(Path(tmp) / "tab.db")
            saved = os.environ.get("DATABASE_PATH")
            os.environ["DATABASE_PATH"] = db_path
            try:
                at = AppTest.from_file(
                    str(ROOT / "app.py"), default_timeout=60
                ).run()
                self.assertFalse(at.exception, msg=[str(e) for e in at.exception])

                labels = [w.label for w in at.number_input]
                for expected in (
                    "Polling interval (seconds)",
                    "Digest hour (0-23)",
                    "Digest batch size",
                    "Max immediate alerts per cycle (0 = unlimited)",
                ):
                    self.assertIn(expected, labels)
                self.assertTrue(any("digest" in w.label.lower() for w in at.checkbox))
                self.assertEqual(len(at.time_input), 2)

                # Change a value and press Save; the choice must be persisted so
                # the monitor picks it up on its next cycle.
                for widget in at.number_input:
                    if widget.label == "Max immediate alerts per cycle (0 = unlimited)":
                        widget.set_value(4)
                at.button[0].click().run()
                self.assertFalse(at.exception, msg=[str(e) for e in at.exception])
            finally:
                try:
                    import streamlit as st

                    st.cache_resource.clear()
                except Exception:  # pragma: no cover - defensive
                    pass
                if saved is None:
                    os.environ.pop("DATABASE_PATH", None)
                else:
                    os.environ["DATABASE_PATH"] = saved

            check = Database(db_path)
            try:
                self.assertEqual(
                    check.get_setting("max_alerts_per_cycle"), "4"
                )
                # Every settings key the dashboard owns must have been written.
                for key in (
                    "poll_interval_seconds",
                    "alert_min_priority",
                    "quiet_hours_start",
                    "quiet_hours_end",
                    "enable_digest",
                    "digest_hour",
                    "digest_max_items",
                    "max_alerts_per_cycle",
                ):
                    self.assertIn(key, check.get_all_settings())
            finally:
                check.close()


if __name__ == "__main__":
    unittest.main()
