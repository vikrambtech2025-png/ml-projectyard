"""IMAP source: read-only Gmail access via an app password.

These tests drive the real ``imaplib`` client against a fake IMAP server
(monkeypatched ``imaplib.IMAP4_SSL``), so no network or credentials are
needed. The most important guarantee is *read-only*: the agent must never be
able to mark, move, or delete a user's mail.
"""

import sys
import unittest
from datetime import datetime, timezone
from email.message import EmailMessage as StdEmailMessage
from email.utils import format_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Config  # noqa: E402
from email_client import EmailSourceError, build_source  # noqa: E402


def _raw_email(subject="Hello", sender="Alice <a@x.com>", body="Body text.",
               date=None):
    """A real RFC822 message, as Gmail would return it over IMAP."""
    msg = StdEmailMessage()
    msg["From"] = sender
    msg["To"] = "me@example.com"
    msg["Subject"] = subject
    msg["Message-ID"] = f"<{subject.replace(' ', '-').lower()}@x.com>"
    msg["Date"] = format_datetime(date or datetime(2026, 10, 19, 9, 0,
                                                  tzinfo=timezone.utc))
    msg.set_content(body)
    return msg.as_bytes()


class _FakeImap:
    """Minimal, recording stand-in for ``imaplib.IMAP4_SSL``."""

    instances = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.calls = []
        self.readonly = None
        self.mailbox = None
        self.logged_in = False
        self.select_ok = "OK"
        self.search_result = ("OK", [b"1"])
        self.fetch_payload = {}
        _FakeImap.instances.append(self)

    # -- session ------------------------------------------------------- #
    def login(self, user, password):
        self.calls.append(("login", user))
        self.logged_in = True
        return "OK", [b"Logged in"]

    def select(self, mailbox="INBOX", readonly=False):
        self.calls.append(("select", mailbox, readonly))
        self.mailbox = mailbox
        self.readonly = readonly
        return self.select_ok, [b"1"]

    def search(self, charset, *criteria):
        self.calls.append(("search", criteria))
        return self.search_result

    def uid(self, command, *args):
        # The UID command must be used for UID-based search/fetch: plain
        # search(None, "UID ALL") corrupts the wire command ("UID UID ALL").
        self.calls.append(("uid", command, args))
        if command == "SEARCH":
            return self.search_result
        if command == "FETCH":
            num = args[0]
            spec = args[-1]
            data = self.fetch_payload.get(num)
            if data is None:
                return "OK", [None]
            return "OK", [(b"1 (BODY[] {%d}" % len(data), data), b")"]
        return "OK", [None]

    def fetch(self, num, spec):
        self.calls.append(("fetch", num, spec))
        data = self.fetch_payload.get(num)
        if data is None:
            return "OK", [None]
        return "OK", [(b"1 (RFC822 {%d}" % len(data), data), b")"]

    def logout(self):
        self.calls.append(("logout",))
        return "BYE", [b"Logging out"]

    def close(self):
        self.calls.append(("close",))
        return "OK", [b"Closed"]


class _ImapSourceTest(unittest.TestCase):
    def setUp(self):
        _FakeImap.instances = []
        self._real = sys.modules.get("imaplib")
        import imaplib

        self._saved = imaplib.IMAP4_SSL
        imaplib.IMAP4_SSL = _FakeImap

    def tearDown(self):
        import imaplib

        imaplib.IMAP4_SSL = self._saved

    def make_source(self, **overrides):
        from imap_client import ImapSource

        cfg = Config(
            gmail_address="user@gmail.com",
            gmail_app_password="abcdefghijklmnop",
            **overrides,
        )
        return ImapSource(cfg)


class ReadOnlyGuaranteeTests(_ImapSourceTest):
    def test_mailbox_is_opened_read_only(self):
        # The single most important guarantee: if the mailbox were opened
        # read-write, merely fetching a message could set the \Seen flag and
        # silently mark the user's mail as read.
        src = self.make_source()
        src._connect()
        selects = [c for c in src._conn.calls if c[0] == "select"]
        self.assertEqual(selects, [("select", "INBOX", True)])

    def test_no_mutating_commands_are_ever_issued(self):
        src = self.make_source()
        src._connect()
        src._conn.fetch_payload = {"1": _raw_email()}
        src.fetch_new()
        issued = {c[0].lower() for c in src._conn.calls}
        for forbidden in ("store", "copy", "expunge", "delete", "append",
                          "move", "create", "rename", "subscribe", "unsubscribe"):
            self.assertNotIn(forbidden, issued)

    def test_uid_commands_are_used_for_search_and_fetch(self):
        # Regression: plain ``search(None, "UID ALL")`` makes imaplib send the
        # wire command ``UID UID ALL``, which Gmail rejects with
        # "SEARCH command error: BAD Could not parse command". UID addressing
        # must go through conn.uid(...) instead.
        src = self.make_source()
        src._connect()
        src._conn.fetch_payload = {"1": _raw_email()}
        src.fetch_new()
        commands = [c[1] for c in src._conn.calls if c[0] == "uid"]
        self.assertIn("SEARCH", commands)
        self.assertIn("FETCH", commands)
        # And no raw search()/fetch() calls are mixed in.
        self.assertFalse([c for c in src._conn.calls if c[0] in ("search", "fetch")])

    def test_sets_the_read_only_peek_fetch(self):
        # BODY.PEEK[] must be used: plain RFC822 would flag the message as read
        # even in a read-only mailbox.
        src = self.make_source()
        src._connect()
        src._conn.fetch_payload = {"1": _raw_email()}
        src.fetch_new()
        fetches = [c for c in src._conn.calls if c[0] == "uid" and c[1] == "FETCH"]
        self.assertTrue(fetches)
        for _, _, args in fetches:
            self.assertIn("PEEK", args[-1])


class FetchTests(_ImapSourceTest):
    def test_parses_messages_into_email_message_objects(self):
        src = self.make_source()
        src._connect()
        src._conn.fetch_payload = {"1": _raw_email(subject="Weekly report")}
        messages = src.fetch_new()
        self.assertEqual(len(messages), 1)
        msg = messages[0]
        self.assertEqual(msg.subject, "Weekly report")
        self.assertEqual(msg.sender_email, "a@x.com")
        self.assertIn("Body text.", msg.body)
        self.assertTrue(msg.message_id)

    def test_resumes_from_a_stored_uid(self):
        src = self.make_source()
        # The scheduler hands sources an arity-0 getter and an arity-1 setter
        # for one opaque cursor value (see MonitorService._wire_cursor_store).
        stored = {"cursor": "9000"}
        src.set_cursor_store(lambda: stored.get("cursor"),
                             lambda value: stored.__setitem__("cursor", value))
        src._connect()
        src._conn.search_result = ("OK", [b"9001"])
        src._conn.fetch_payload = {"9001": _raw_email()}
        src.fetch_new()
        # The search must be bounded by the stored UID (exclusive: 9000 was
        # already ingested), not re-scan the whole inbox.
        searches = [c for c in src._conn.calls if c[0] == "uid" and c[1] == "SEARCH"]
        self.assertTrue(searches)
        criteria = " ".join(str(a) for a in searches[-1][2])
        self.assertIn("9001:*", criteria)
        self.assertNotIn("ALL", criteria)

    def test_advances_the_cursor_after_a_successful_sweep(self):
        src = self.make_source()
        stored = {}
        src.set_cursor_store(lambda: stored.get("cursor"),
                             lambda value: stored.__setitem__("cursor", value))
        src._connect()
        src._conn.search_result = ("OK", [b"42"])
        src._conn.fetch_payload = {"42": _raw_email()}
        src.fetch_new()
        self.assertEqual(stored.get("cursor"), "42")

    def test_cursor_store_matches_the_scheduler_contract(self):
        # Regression: the scheduler wires an arity-0 getter and an arity-1
        # setter (MonitorService._wire_cursor_store). A source that called the
        # getter with a key would raise TypeError there, be swallowed, and
        # silently re-sweep the whole inbox forever.
        from database import Database
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "cursor.db")
            try:
                src = self.make_source()
                src.set_cursor_store(
                    lambda: db.get_state("mail_cursor"),
                    lambda value: db.set_state("mail_cursor", str(value)),
                )
                src._connect()
                src._conn.search_result = ("OK", [b"777"])
                src._conn.fetch_payload = {"777": _raw_email()}
                src.fetch_new()
                self.assertEqual(db.get_state("mail_cursor"), "777")
            finally:
                db.close()

    def test_skips_unparsable_messages_without_failing_the_batch(self):
        src = self.make_source()
        src._connect()
        src._conn.search_result = ("OK", [b"1 2"])
        src._conn.fetch_payload = {"1": b"not a real email at all\n\n\x00",
                                   "2": _raw_email(subject="Survivor")}
        messages = src.fetch_new()
        subjects = [m.subject for m in messages]
        self.assertIn("Survivor", subjects)

    def test_returns_empty_when_there_is_no_new_mail(self):
        src = self.make_source()
        src._connect()
        src._conn.search_result = ("OK", [b""])
        self.assertEqual(src.fetch_new(), [])


class FailureTests(_ImapSourceTest):
    def test_login_failure_is_non_retryable_and_actionable(self):
        src = self.make_source()

        class Rejecting(_FakeImap):
            def login(self, user, password):
                import imaplib

                raise imaplib.IMAP4.error(
                    "AUTHENTICATIONFAILED Invalid credentials"
                )

        import imaplib

        imaplib.IMAP4_SSL = Rejecting
        with self.assertRaises(EmailSourceError) as ctx:
            src._connect()
        self.assertFalse(getattr(ctx.exception, "retryable", True))
        self.assertIn("app password", str(ctx.exception).lower())

    def test_network_failure_is_retryable(self):
        src = self.make_source()

        class Offline(_FakeImap):
            def __init__(self, *a, **kw):
                raise OSError("connection refused")

        import imaplib

        imaplib.IMAP4_SSL = Offline
        with self.assertRaises(EmailSourceError) as ctx:
            src._connect()
        self.assertTrue(getattr(ctx.exception, "retryable", True))

    def test_missing_credentials_are_reported_clearly(self):
        from imap_client import ImapSource

        cfg = Config(gmail_address="", gmail_app_password="")
        with self.assertRaises(EmailSourceError) as ctx:
            ImapSource(cfg)._connect()
        self.assertIn("GMAIL_ADDRESS", str(ctx.exception))

    def test_health_reports_failure_without_raising(self):
        src = self.make_source()

        class Offline(_FakeImap):
            def __init__(self, *a, **kw):
                raise OSError("down")

        import imaplib

        imaplib.IMAP4_SSL = Offline
        health = src.health()
        self.assertFalse(health["ok"])
        self.assertIn("detail", health)


class ConfigTests(unittest.TestCase):
    def test_app_password_spaces_are_stripped(self):
        # Google displays the password as "abcd efgh ijkl mnop"; users paste it
        # with spaces, which would otherwise fail authentication.
        cfg = Config.from_env.__wrapped__ if hasattr(Config.from_env, "__wrapped__") else None
        from imap_client import normalize_app_password

        self.assertEqual(normalize_app_password("abcd efgh ijkl mnop"),
                         "abcdefghijklmnop")
        self.assertEqual(normalize_app_password("abcdefghijklmnop"),
                         "abcdefghijklmnop")

    def test_factory_builds_the_imap_source_when_enabled(self):
        cfg = Config(
            gmail_imap_enabled=True,
            gmail_address="user@gmail.com",
            gmail_app_password="abcdefghijklmnop",
        )
        source = build_source(cfg)
        self.assertEqual(source.name, "imap")


if __name__ == "__main__":
    unittest.main()
