"""WhatsApp (CallMeBot) channel: request building, error handling, config gating."""

import sys
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Config, ConfigError, _norm_phone  # noqa: E402
from database import Database  # noqa: E402
from notification_service import (  # noqa: E402
    WHATSAPP_TEXT_LIMIT,
    NotificationService,
    WhatsAppChannel,
)


class FakeResponse:
    def __init__(self, body: bytes = b"Message Sent", status: int = 200):
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class PhoneNormalizationTests(unittest.TestCase):
    def test_adds_plus_and_strips_separators(self):
        self.assertEqual(_norm_phone("+91 96775-50840"), "+919677550840")
        self.assertEqual(_norm_phone("(91) 9677550840"), "+919677550840")

    def test_empty(self):
        self.assertEqual(_norm_phone(""), "")


class WhatsAppChannelTests(unittest.TestCase):
    def test_unavailable_without_config(self):
        ok, detail = WhatsAppChannel("", "").available()
        self.assertFalse(ok)
        self.assertIn("WHATSAPP", detail)

    def test_send_builds_expected_request(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            return FakeResponse()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            sent = WhatsAppChannel("+919677550840", "KEY123").send(
                "Subject", "Body", "urgent"
            )
        self.assertTrue(sent)
        self.assertIn("api.callmebot.com/whatsapp.php", captured["url"])
        self.assertIn("phone=%2B919677550840", captured["url"])
        self.assertIn("apikey=KEY123", captured["url"])

    def test_send_detects_error_payload(self):
        with mock.patch(
            "urllib.request.urlopen",
            lambda req, timeout=None: FakeResponse(b"Error: invalid apikey"),
        ):
            self.assertFalse(WhatsAppChannel("+911", "x").send("t", "b", "urgent"))

    def test_send_handles_network_failure(self):
        def boom(req, timeout=None):
            raise urllib.error.URLError("no network")

        with mock.patch("urllib.request.urlopen", boom):
            self.assertFalse(WhatsAppChannel("+911", "x").send("t", "b", "urgent"))

    def test_long_text_is_bounded_for_the_url(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            return FakeResponse()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            WhatsAppChannel("+911", "x").send("Digest", "x" * 5000, "normal")

        sent = urllib.parse.parse_qs(
            urllib.parse.urlparse(captured["url"]).query
        )["text"][0]
        self.assertLessEqual(len(sent), WHATSAPP_TEXT_LIMIT)


class WhatsAppConfigTests(unittest.TestCase):
    def test_validation_requires_phone_and_key(self):
        with self.assertRaises(ConfigError):
            Config(enable_whatsapp=True).validate()

    def test_valid_config_passes(self):
        Config(
            enable_whatsapp=True,
            whatsapp_phone="+919677550840",
            whatsapp_apikey="KEY",
        ).validate()

    def test_service_includes_whatsapp_channel(self):
        cfg = Config(
            enable_whatsapp=True,
            whatsapp_phone="+919677550840",
            whatsapp_apikey="KEY",
            enable_desktop_notifications=False,
        )
        svc = NotificationService(cfg, Database(":memory:"))
        self.assertIn("whatsapp", [c.name for c in svc.channels])


if __name__ == "__main__":
    unittest.main()
