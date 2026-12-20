"""Robustness against untrusted / malformed input.

The 24/7 agent reads mail from the internet, so both the Gmail payload and the
OAuth step must be treated as untrusted. This module proves that:

* a malformed message cannot raise out of the parser,
* a malformed message cannot abort a fetch batch (the original wedge bug),
* an auth failure mid-run is surfaced instead of silently ignored,
* a broken/expired/corrupt token produces an actionable error, not a crash,
* an unexpected exception never kills the monitoring loop.

No network and no Google libraries are required: the client libraries are
stubbed via ``sys.modules`` and the Gmail service is faked.
"""

import base64
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import email_client  # noqa: E402
from config import Config  # noqa: E402
from database import Database  # noqa: E402
from email_client import EmailSource, EmailSourceError, GmailSource  # noqa: E402
from email_processor import parse_gmail_message  # noqa: E402
from notification_service import (  # noqa: E402
    TOAST_BODY_LIMIT,
    TOAST_TITLE_LIMIT,
    ConsoleChannel,
    NotificationService,
    WindowsDesktopChannel,
    _toast_text,
)
from scheduler import MonitorService  # noqa: E402


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii")


# --------------------------------------------------------------------------- #
# Adversarial parsing
# --------------------------------------------------------------------------- #
class AdversarialParseTests(unittest.TestCase):
    """``parse_gmail_message`` must be total: any shape, no exception."""

    def test_payload_is_a_list(self):
        msg = parse_gmail_message({"id": "m1", "payload": [1, 2, 3]})
        self.assertEqual(msg.message_id, "m1")
        self.assertEqual(msg.body, "")
        self.assertEqual(msg.subject, "")

    def test_parts_is_a_dict_and_junk_headers(self):
        msg = parse_gmail_message({
            "id": "m1",
            "payload": {
                "mimeType": "text/plain",
                "parts": {"not": "a list"},
                "headers": [
                    None,
                    42,
                    {"name": None, "value": 7},
                    {"name": "Subject", "value": 42},
                ],
            },
        })
        self.assertEqual(msg.subject, "42")
        self.assertEqual(msg.body, "")

    def test_deeply_nested_parts_do_not_recurse_forever(self):
        root = {"mimeType": "multipart/mixed", "parts": []}
        node = root
        for _ in range(300):
            child = {"mimeType": "multipart/mixed", "parts": []}
            node["parts"].append(child)
            node = child
        node["mimeType"] = "text/plain"
        node["body"] = {"data": _b64("very deep")}
        msg = parse_gmail_message({"id": "m1", "payload": root})
        self.assertEqual(msg.message_id, "m1")  # survived the depth cap

    def test_garbage_types_and_encodings(self):
        msg = parse_gmail_message({
            "id": 123,
            "threadId": None,
            "snippet": 42,
            "labelIds": "UNREAD",          # string, not a list
            "internalDate": "not-a-number",
            "payload": {
                "mimeType": "text/plain",
                "body": {"data": "!!!not-base64!!!"},
                "headers": [
                    {"name": "From", "value": None},
                    {"name": "Subject", "value": None},
                    {"name": "Date", "value": "garbage"},
                ],
            },
        })
        self.assertEqual(msg.message_id, "123")
        self.assertEqual(msg.sender, "")
        self.assertEqual(msg.subject, "")
        self.assertEqual(msg.labels, [])
        self.assertIsInstance(msg.received_at, str)

    def test_non_dict_raw(self):
        for bad in (None, [], "nope", 7):
            msg = parse_gmail_message(bad)
            self.assertEqual(msg.message_id, "")
            self.assertIsInstance(msg.body, str)

    def test_html_is_sanitised_and_attachments_are_not_downloaded(self):
        msg = parse_gmail_message({
            "id": "m1",
            "payload": {
                "mimeType": "multipart/mixed",
                "parts": [
                    {
                        "mimeType": "text/html",
                        "body": {"data": _b64(
                            "<p>Hi <b>there</b></p><script>alert(1)</script>"
                        )},
                    },
                    {
                        "mimeType": "application/pdf",
                        "filename": "invoice.pdf",
                        "body": {"attachmentId": "a1", "data": _b64("MALWARE")},
                    },
                ],
            },
        })
        self.assertIn("Hi there", msg.body)
        self.assertNotIn("alert", msg.body)
        self.assertNotIn("MALWARE", msg.body)  # never decoded/stored
        self.assertTrue(msg.has_attachments)
        self.assertEqual(msg.attachment_names, ["invoice.pdf"])


# --------------------------------------------------------------------------- #
# Gmail fetch resilience (fake service, no network)
# --------------------------------------------------------------------------- #
class _Result:
    def __init__(self, value=None, error=None):
        self._value = value
        self._error = error

    def execute(self):
        if self._error is not None:
            raise self._error
        return self._value


class _Messages:
    def __init__(self, listing, responses):
        self._listing = listing
        self._responses = responses

    def list(self, **kwargs):
        # Mirror the real API shape: {"messages": [{"id": ...}, ...]}
        return _Result(value={"messages": self._listing})

    def get(self, **kwargs):
        item = self._responses.get(kwargs.get("id"))
        if isinstance(item, Exception):
            return _Result(error=item)
        return _Result(value=item)


class _Users:
    def __init__(self, messages):
        self._messages = messages

    def messages(self):
        return self._messages

    def getProfile(self, **kwargs):
        return _Result(value={"emailAddress": "me@example.com"})


class FakeService:
    def __init__(self, listing, responses):
        self._messages = _Messages(listing, responses)

    def users(self):
        return _Users(self._messages)


class FakeHttpError(Exception):
    def __init__(self, status, reason="fake"):
        super().__init__(f"HTTP {status} {reason}")
        self.resp = SimpleNamespace(
            status=status, reason=reason, get=lambda key, default=None: default
        )


def _raw(mid, subject="Hello", body="hello world"):
    return {
        "id": mid,
        "threadId": mid,
        "snippet": body,
        "internalDate": "1700000000000",
        "labelIds": ["UNREAD", "INBOX"],
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": "Alice <alice@example.com>"},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": "Mon, 20 Oct 2025 10:00:00 +0000"},
            ],
            "body": {"data": _b64(body)},
        },
    }


class GmailFetchResilienceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _source(self, listing, responses):
        cfg = Config(
            database_path=Path(self.tmp.name) / "x.db",
            gmail_credentials_file=Path(self.tmp.name) / "credentials.json",
            gmail_token_file=Path(self.tmp.name) / "token.json",
            store_email_body=True,
        )
        source = GmailSource(cfg)
        source._service = FakeService(listing, responses)  # bypass real auth
        return source

    def test_returns_good_messages(self):
        source = self._source(
            [{"id": "m1"}, {"id": "m2"}],
            {"m1": _raw("m1", subject="One"), "m2": _raw("m2", subject="Two")},
        )
        msgs = source.fetch_new()
        self.assertEqual([m.subject for m in msgs], ["One", "Two"])
        self.assertEqual(msgs[0].sender_email, "alice@example.com")

    def test_unparseable_message_is_skipped_and_others_survive(self):
        """The original wedge: one bad message aborted the whole batch."""
        source = self._source(
            [{"id": "m1"}, {"id": "m2"}, {"id": "m3"}],
            {
                "m1": _raw("m1"),
                "m2": _raw("m2"),
                "m3": _raw("m3"),
            },
        )
        real = email_client.parse_gmail_message

        def flaky(raw, *, include_body=True):
            if raw.get("id") == "m2":
                raise ValueError("malformed MIME structure")
            return real(raw, include_body=include_body)

        with mock.patch.object(email_client, "parse_gmail_message", side_effect=flaky):
            msgs = source.fetch_new()
        self.assertEqual([m.message_id for m in msgs], ["m1", "m3"])

    def test_partial_transport_failure_still_returns_the_rest(self):
        source = self._source(
            [{"id": "m1"}, {"id": "m2"}],
            {"m1": _raw("m1"), "m2": FakeHttpError(503)},
        )
        self.assertEqual([m.message_id for m in source.fetch_new()], ["m1"])

    def test_mid_run_auth_failure_is_surfaced_as_non_retryable(self):
        """A revoked token must not be silently swallowed per-message."""
        source = self._source(
            [{"id": "m1"}, {"id": "m2"}],
            {"m1": _raw("m1"), "m2": FakeHttpError(401)},
        )
        with self.assertRaises(EmailSourceError) as ctx:
            source.fetch_new()
        self.assertFalse(ctx.exception.retryable)
        self.assertIn("auth_expired", str(ctx.exception))

    def test_total_transport_failure_is_retryable(self):
        source = self._source(
            [{"id": "m1"}, {"id": "m2"}],
            {"m1": FakeHttpError(503), "m2": FakeHttpError(503)},
        )
        with self.assertRaises(EmailSourceError) as ctx:
            source.fetch_new()
        self.assertTrue(ctx.exception.retryable)

    def test_reference_without_an_id_is_skipped(self):
        source = self._source(
            [{"id": "m1"}, {}, {"nope": 1}, "junk"],
            {"m1": _raw("m1")},
        )
        self.assertEqual([m.message_id for m in source.fetch_new()], ["m1"])

    def test_empty_listing(self):
        self.assertEqual(self._source([], {}).fetch_new(), [])

    def test_health_reports_the_authenticated_account(self):
        source = self._source([], {})
        self.assertEqual(source.health()["ok"], True)
        self.assertIn("me@example.com", source.health()["detail"])


# --------------------------------------------------------------------------- #
# OAuth failure handling (stubbed google libraries, no network)
# --------------------------------------------------------------------------- #
def _module(name, **attrs):
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def _creds_class(result=None, error=None):
    class Credentials:
        @staticmethod
        def from_authorized_user_file(path, scopes):
            if error is not None:
                raise error
            return result

    return Credentials


def _flow_class(run_result=None, run_error=None):
    class InstalledAppFlow:
        @staticmethod
        def from_client_secrets_file(path, scopes):
            return InstalledAppFlow()

        def run_local_server(self, port=0):
            if run_error is not None:
                raise run_error
            return run_result

    return InstalledAppFlow


def _fake_google(creds_class, flow_class, build):
    return {
        "google": _module("google"),
        "google.auth": _module("google.auth"),
        "google.auth.transport": _module("google.auth.transport"),
        "google.auth.transport.requests": _module(
            "google.auth.transport.requests", Request=lambda: "request"
        ),
        "google.oauth2": _module("google.oauth2"),
        "google.oauth2.credentials": _module(
            "google.oauth2.credentials", Credentials=creds_class
        ),
        "google_auth_oauthlib": _module("google_auth_oauthlib"),
        "google_auth_oauthlib.flow": _module(
            "google_auth_oauthlib.flow", InstalledAppFlow=flow_class
        ),
        "googleapiclient": _module("googleapiclient"),
        "googleapiclient.discovery": _module("googleapiclient.discovery", build=build),
    }


class _CredsStub:
    def __init__(self, valid=True, expired=False, refresh_token="rt", payload="{}"):
        self.valid = valid
        self.expired = expired
        self.refresh_token = refresh_token
        self.payload = payload

    def refresh(self, request):
        self.valid = True

    def to_json(self):
        return self.payload


class GmailAuthResilienceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _config(self, token_text='{"token": "old"}'):
        cfg = Config(
            database_path=Path(self.tmp.name) / "x.db",
            gmail_credentials_file=Path(self.tmp.name) / "credentials.json",
            gmail_token_file=Path(self.tmp.name) / "token.json",
        )
        if token_text is not None:
            cfg.gmail_token_file.write_text(token_text, encoding="utf-8")
        return cfg

    def test_corrupt_token_without_credentials_is_actionable(self):
        cfg = self._config(token_text="this is not json")
        modules = _fake_google(
            _creds_class(error=ValueError("corrupt token")),
            _flow_class(),
            lambda *a, **k: None,
        )
        with mock.patch.dict(sys.modules, modules):
            with self.assertRaises(EmailSourceError) as ctx:
                GmailSource(cfg)._authenticate()
        self.assertFalse(ctx.exception.retryable)
        self.assertIn("OAuth client file not found", str(ctx.exception))

    def test_consent_failure_is_actionable(self):
        cfg = self._config()
        cfg.gmail_credentials_file.write_text("{}", encoding="utf-8")
        modules = _fake_google(
            _creds_class(error=ValueError("corrupt token")),
            _flow_class(run_error=RuntimeError("browser closed")),
            lambda *a, **k: None,
        )
        with mock.patch.dict(sys.modules, modules):
            with self.assertRaises(EmailSourceError) as ctx:
                GmailSource(cfg)._authenticate()
        self.assertFalse(ctx.exception.retryable)
        self.assertIn("OAuth consent failed", str(ctx.exception))

    def test_successful_consent_caches_the_token(self):
        cfg = self._config()
        cfg.gmail_credentials_file.write_text("{}", encoding="utf-8")
        sentinel = object()
        modules = _fake_google(
            _creds_class(error=ValueError("corrupt token")),
            _flow_class(run_result=_CredsStub(payload='{"token": "new"}')),
            lambda *a, **k: sentinel,
        )
        with mock.patch.dict(sys.modules, modules):
            service = GmailSource(cfg)._authenticate()
        self.assertIs(service, sentinel)
        self.assertEqual(
            cfg.gmail_token_file.read_text(encoding="utf-8"), '{"token": "new"}'
        )

    def test_token_cache_failure_is_not_fatal(self):
        cfg = self._config()
        cfg.gmail_credentials_file.write_text("{}", encoding="utf-8")

        class BadCreds:
            def to_json(self):
                raise OSError("disk full")

        sentinel = object()
        modules = _fake_google(
            _creds_class(error=ValueError("corrupt token")),
            _flow_class(run_result=BadCreds()),
            lambda *a, **k: sentinel,
        )
        with mock.patch.dict(sys.modules, modules):
            self.assertIs(GmailSource(cfg)._authenticate(), sentinel)
        # The stale token is left untouched: caching failed, auth still worked.
        self.assertEqual(
            cfg.gmail_token_file.read_text(encoding="utf-8"), '{"token": "old"}'
        )

    def test_valid_cached_token_skips_consent(self):
        cfg = self._config()
        sentinel = object()
        modules = _fake_google(
            _creds_class(result=_CredsStub(valid=True)),
            _flow_class(run_error=AssertionError("consent must not be attempted")),
            lambda *a, **k: sentinel,
        )
        with mock.patch.dict(sys.modules, modules):
            self.assertIs(GmailSource(cfg)._authenticate(), sentinel)

    def test_client_init_failure_is_retryable(self):
        cfg = self._config()
        cfg.gmail_credentials_file.write_text("{}", encoding="utf-8")

        def boom(*args, **kwargs):
            raise RuntimeError("no network")

        modules = _fake_google(
            _creds_class(result=_CredsStub(valid=True)), _flow_class(), boom
        )
        with mock.patch.dict(sys.modules, modules):
            with self.assertRaises(EmailSourceError) as ctx:
                GmailSource(cfg)._authenticate()
        self.assertTrue(ctx.exception.retryable)


# --------------------------------------------------------------------------- #
# Windows toast limits
# --------------------------------------------------------------------------- #
class DesktopToastTests(unittest.TestCase):
    """plyer posts from a thread, so over-long text is silently dropped.

    The channel must therefore bound the text *before* calling the backend.
    """

    def test_fit_collapses_whitespace(self):
        self.assertEqual(_toast_text("a\n\n  b\tc ", 100), "a b c")

    def test_fit_leaves_short_text_alone(self):
        self.assertEqual(_toast_text("hello", 100), "hello")

    def test_fit_truncates_with_marker(self):
        out = _toast_text("x" * 400, 20)
        self.assertEqual(len(out), 20)
        self.assertTrue(out.endswith("..."))

    def test_send_bounds_title_and_body(self):
        channel = WindowsDesktopChannel()
        captured = {}

        class FakeNotifier:
            def notify(self, title, message, timeout=10):
                captured["title"] = title
                captured["message"] = message

        channel._notifier = FakeNotifier()
        channel._backend = "plyer"

        self.assertTrue(channel.send("T" * 200, "B" * 700, "urgent"))
        self.assertLessEqual(len(captured["title"]), TOAST_TITLE_LIMIT)
        self.assertLessEqual(len(captured["message"]), TOAST_BODY_LIMIT)

    def test_the_important_head_survives_truncation(self):
        body = (
            "From: verylongsender@example.com\n"
            "Priority: URGENT | Category: Urgent\n"
            "Summary: " + "y" * 400
        )
        out = _toast_text(body, TOAST_BODY_LIMIT)
        self.assertIn("From: ", out)
        self.assertIn("Priority: URGENT", out)

    def test_real_alert_fits_the_windows_struct(self):
        """Regression: a 375-char alert used to raise inside plyer's thread."""
        from email_processor import EmailMessage
        from ai_analyzer import AnalysisResult

        message = EmailMessage(
            message_id="m1",
            sender="Placement Cell <placement@college.edu>",
            subject="URGENT: Final registration closes TODAY at 5 PM",
            snippet="register now",
        )
        result = AnalysisResult(
            priority="urgent",
            category="Urgent",
            summary=(
                "Registration for the placement drive closes today at 5 PM and "
                "the portal will not accept late submissions under any pretext."
            ),
            action_items=["Complete the registration form"],
            deadlines=["2026-10-20 17:00"],
            phishing_flags=[],
            suggested_action="Open the portal now and complete the registration.",
            analyzer="rules",
        )
        title, body = NotificationService.format_email(message, result)
        self.assertGreater(len(body), 255)  # this is why truncation is needed
        self.assertLessEqual(len(_toast_text(title, TOAST_TITLE_LIMIT)), 63)
        self.assertLessEqual(len(_toast_text(body, TOAST_BODY_LIMIT)), 255)


# --------------------------------------------------------------------------- #
# The monitoring loop must survive anything
# --------------------------------------------------------------------------- #
class _ExplodingSource(EmailSource):
    name = "exploding"

    def __init__(self, fail_times=1):
        self.fail_times = fail_times
        self.fetch_calls = 0

    def fetch_new(self, max_results=25):
        self.fetch_calls += 1
        if self.fetch_calls <= self.fail_times:
            raise AttributeError("boom: malformed data escaped the parser")
        return []

    def health(self):
        return {"source": self.name, "ok": True, "detail": "ok"}


class _BadHealthSource(EmailSource):
    name = "bad-health"

    def fetch_new(self, max_results=25):
        return []

    def health(self):
        raise RuntimeError("health blew up")


class LoopResilienceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = str(Path(self.tmp.name) / "loop.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _service(self, source):
        cfg = Config(
            database_path=Path(self.db_path),
            enable_desktop_notifications=False,
            quiet_hours_start="00:00",
            quiet_hours_end="00:00",
        )
        db = Database(self.db_path)
        notifier = NotificationService(cfg, db, channels=[ConsoleChannel()])
        return MonitorService(cfg, source=source, notifier=notifier, db=db)

    def test_unexpected_error_does_not_crash_the_loop(self):
        source = _ExplodingSource(fail_times=1)
        service = self._service(source)
        waits = []
        service.run_forever(max_cycles=1, sleep_fn=waits.append)

        self.assertEqual(source.fetch_calls, 1, "the loop must not crash")
        self.assertTrue(waits, "the failed cycle must back off, not hot-loop")

        health = json.loads(service.db.get_state("health") or "{}")
        self.assertFalse(health["ok"])
        self.assertIn("unexpected error", health["detail"])
        self.assertIn("AttributeError", service.db.get_state("last_error"))
        service.close()

    def test_loop_recovers_after_an_unexpected_error(self):
        source = _ExplodingSource(fail_times=1)
        service = self._service(source)
        waits = []
        service.run_forever(max_cycles=2, sleep_fn=waits.append)

        self.assertEqual(source.fetch_calls, 2, "it must try again next cycle")
        health = json.loads(service.db.get_state("health") or "{}")
        self.assertTrue(health["ok"])
        self.assertEqual(service.db.get_state("last_error"), "")
        service.close()

    def test_source_health_failure_cannot_break_a_cycle(self):
        service = self._service(_BadHealthSource())
        stats = service.run_once()  # must not raise
        self.assertEqual(stats["errors"], 0)

        health = json.loads(service.db.get_state("health") or "{}")
        self.assertFalse(health["ok"])
        self.assertIn("health check failed", health["detail"])
        service.close()

    def test_startup_health_failure_does_not_prevent_monitoring(self):
        service = self._service(_BadHealthSource())
        waits = []
        service.run_forever(max_cycles=1, sleep_fn=waits.append)
        self.assertEqual(waits, [])  # a clean cycle needs no backoff
        self.assertIsNotNone(service.db.get_state("last_sync"))
        service.close()


if __name__ == "__main__":
    unittest.main()
