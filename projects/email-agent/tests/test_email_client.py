"""Email sources: error classification, cursor behaviour, factory selection.

These tests need no network and no Google credentials.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Config  # noqa: E402
from email_client import (  # noqa: E402
    EmailSourceError,
    GmailSource,
    MockEmailSource,
    build_source,
    classify_gmail_failure,
)


class ClassifyFailureTests(unittest.TestCase):
    def test_network_error_is_retryable(self):
        self.assertEqual(classify_gmail_failure(None), (True, "network_error"))

    def test_unauthorized_is_not_retryable(self):
        retryable, note = classify_gmail_failure(401)
        self.assertFalse(retryable)
        self.assertEqual(note, "auth_expired")

    def test_rate_limit_is_retryable(self):
        self.assertEqual(classify_gmail_failure(429), (True, "rate_limited"))
        self.assertEqual(
            classify_gmail_failure(403, "RateLimitExceeded"), (True, "rate_limited")
        )

    def test_plain_forbidden_is_not_retryable(self):
        self.assertEqual(classify_gmail_failure(403, "Forbidden"), (False, "forbidden"))

    def test_server_error_is_retryable(self):
        self.assertEqual(classify_gmail_failure(503), (True, "server_error"))


class ErrorFlagTests(unittest.TestCase):
    def test_defaults_are_retryable(self):
        err = EmailSourceError("boom")
        self.assertTrue(err.retryable)
        self.assertIsNone(err.retry_after)

    def test_flags_can_be_set(self):
        err = EmailSourceError("quota", retryable=False, retry_after=42.0)
        self.assertFalse(err.retryable)
        self.assertEqual(err.retry_after, 42.0)


class MockSourceTests(unittest.TestCase):
    def test_cursor_is_exhausted_once(self):
        src = MockEmailSource()
        first = src.fetch_new(max_results=100)
        self.assertGreater(len(first), 0)
        self.assertEqual(src.fetch_new(), [])
        self.assertIn("left", src.health()["detail"])


class FactoryTests(unittest.TestCase):
    def test_force_mock_returns_mock_source(self):
        cfg = Config(use_mock_source=False)
        self.assertIsInstance(build_source(cfg, force_mock=True), MockEmailSource)

    def test_use_mock_source_flag_returns_mock_source(self):
        self.assertIsInstance(build_source(Config(use_mock_source=True)), MockEmailSource)

    def test_otherwise_gmail_source(self):
        self.assertIsInstance(build_source(Config()), GmailSource)

    def test_gmail_source_without_libraries_or_credentials_reports_health(self):
        # No network call: health() catches and reports instead of raising.
        health = GmailSource(Config()).health()
        self.assertIn("source", health)
        self.assertEqual(health["source"], "gmail")


if __name__ == "__main__":
    unittest.main()
