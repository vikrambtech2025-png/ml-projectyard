"""Telegram channel: request building, untrusted-content escaping, failures.

Email content is untrusted, and Telegram interprets markup. These tests pin
down that (a) untrusted text is escaped so it can never inject a link or a tag,
(b) nothing we send can silently fail because of formatting (unbalanced
entities or an over-long message), and (c) the network is never trusted to
report success.
"""

import io
import sys
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Config, ConfigError  # noqa: E402
from database import Database  # noqa: E402
from notification_service import (  # noqa: E402
    TELEGRAM_TEXT_LIMIT,
    NotificationService,
    TelegramChannel,
)


class FakeResponse:
    def __init__(self, body: bytes = b'{"ok":true}', status: int = 200):
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def parse_request(req) -> tuple:
    """Return (url, parsed_body_dict) for a captured urlopen request."""
    body = {}
    if getattr(req, "data", None):
        body = {
            k: v[0]
            for k, v in urllib.parse.parse_qs(req.data.decode("utf-8")).items()
        }
    return req.full_url, body


class TelegramChannelTests(unittest.TestCase):
    def test_unavailable_without_config(self):
        ok, detail = TelegramChannel("", "").available()
        self.assertFalse(ok)
        self.assertIn("TELEGRAM", detail)

    def test_send_builds_expected_request(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"], captured["body"] = parse_request(req)
            return FakeResponse()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            sent = TelegramChannel("BOTTOKEN", "12345").send(
                "Subject", "Body", "urgent"
            )
        self.assertTrue(sent)
        self.assertIn("api.telegram.org/botBOTTOKEN/sendMessage", captured["url"])
        self.assertEqual(captured["body"]["chat_id"], "12345")
        self.assertEqual(captured["body"]["parse_mode"], "HTML")
        self.assertEqual(captured["body"]["disable_web_page_preview"], "true")
        # Our own formatting survives; the text is present in full.
        self.assertIn("<b>Subject</b>", captured["body"]["text"])
        self.assertIn("Body", captured["body"]["text"])

    def test_untrusted_content_cannot_inject_markup(self):
        """A hostile subject/body must arrive as inert text, never as a tag."""
        title = "[pay](http://evil.example/p) <b>bold</b>"
        body = ("From: Attacker <evil@example.com>\n"
                "Link: https://evil.example/a<x> & <script>alert(1)</script>")
        text = TelegramChannel.format_text(title, body)

        # Untrusted angle brackets/ampersands are escaped...
        self.assertIn("&lt;b&gt;bold&lt;/b&gt;", text)
        self.assertIn("&amp;", text)
        self.assertIn("&lt;script&gt;", text)
        # ...so the only real tag left is the one we added ourselves.
        self.assertEqual(text.count("<b>"), 1)
        self.assertEqual(text.count("</b>"), 1)
        self.assertNotIn("<b>bold</b>", text)
        self.assertNotIn("<script>", text)

    def test_send_handles_network_failure(self):
        def boom(req, timeout=None):
            raise urllib.error.URLError("no network")

        with mock.patch("urllib.request.urlopen", boom):
            self.assertFalse(TelegramChannel("t", "1").send("t", "b", "urgent"))

    def test_send_handles_http_error(self):
        def boom(req, timeout=None):
            raise urllib.error.HTTPError(
                req.full_url, 400, "Bad Request", {},
                io.BytesIO(b'{"ok":false,"description":"chat not found"}'),
            )

        with mock.patch("urllib.request.urlopen", boom):
            self.assertFalse(TelegramChannel("t", "1").send("t", "b", "urgent"))

    def test_send_detects_ok_false_on_http_200(self):
        """Telegram can answer 200 with ok:false; that is still a failure."""
        with mock.patch(
            "urllib.request.urlopen",
            lambda req, timeout=None: FakeResponse(
                b'{"ok":false,"description":"bot was blocked by the user"}'
            ),
        ):
            self.assertFalse(TelegramChannel("t", "1").send("t", "b", "urgent"))

    def test_long_message_is_bounded_without_breaking_html(self):
        """A big digest must fit the 4096 limit and never end mid-entity."""
        text = TelegramChannel.format_text("Digest", "&" * 5000)
        self.assertLessEqual(len(text), TELEGRAM_TEXT_LIMIT)
        self.assertTrue(text.endswith("..."))
        self.assertNotRegex(text, r"&[A-Za-z#0-9]*$")

    def test_escaped_text_survives_a_normal_alert(self):
        channel = TelegramChannel("t", "1")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["body"] = parse_request(req)[1]
            return FakeResponse()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            self.assertTrue(
                channel.send("URGENT something", "Summary: pay now", "urgent")
            )
        self.assertIn("Summary: pay now", captured["body"]["text"])


class TelegramConfigTests(unittest.TestCase):
    def test_validation_requires_token_and_chat(self):
        with self.assertRaises(ConfigError):
            Config(enable_telegram=True).validate()
        with self.assertRaises(ConfigError):
            Config(enable_telegram=True, telegram_bot_token="t").validate()

    def test_valid_config_passes(self):
        Config(
            enable_telegram=True,
            telegram_bot_token="t",
            telegram_chat_id="1",
        ).validate()

    def test_service_includes_telegram_channel(self):
        cfg = Config(
            enable_telegram=True,
            telegram_bot_token="t",
            telegram_chat_id="1",
            enable_desktop_notifications=False,
        )
        svc = NotificationService(cfg, Database(":memory:"))
        self.assertIn("telegram", [c.name for c in svc.channels])


if __name__ == "__main__":
    unittest.main()
