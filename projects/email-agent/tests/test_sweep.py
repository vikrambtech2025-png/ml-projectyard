"""Paged sweep and the incremental resume cursor.

The agent never marks mail as read (read-only scope). These tests pin the
properties that make that safe for a 24/7 agent:

* the sweep follows ``nextPageToken`` instead of only ever reading the first
  ``maxResults`` messages (the old silent 25-message cap),
* it resumes from a persisted cursor so a restart re-reads only new mail, and
  it never advances the cursor past a truncated (unfinished) sweep,
* once a cursor exists the sweep detects mail the user has already read on
  another device, so "newly received" is not silently narrowed to "still
  unread at poll time".

No network and no Google libraries: the Gmail service is faked.
"""

import base64
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import Config, ConfigError  # noqa: E402
from database import Database  # noqa: E402
from email_client import (  # noqa: E402
    EMPTY_SWEEP_BACKDATE_MS,
    MAX_CURSOR_STALL_SWEEPS,
    EmailSourceError,
    GmailSource,
)
from scheduler import STATE_MAIL_CURSOR, MonitorService  # noqa: E402


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii")


def _raw(mid: str, subject: str, ms: str) -> dict:
    return {
        "id": mid,
        "threadId": mid,
        "snippet": "body text",
        "internalDate": ms,
        "labelIds": ["UNREAD", "INBOX"],
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": "Alice <alice@example.com>"},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": "Mon, 20 Oct 2025 10:00:00 +0000"},
            ],
            "body": {"data": _b64("hello world")},
        },
    }


class _Result:
    def __init__(self, value=None, error=None):
        self._value = value
        self._error = error

    def execute(self):
        if self._error is not None:
            raise self._error
        return self._value


class _Messages:
    """A page-aware fake of ``users().messages()``.

    ``pages`` is a list of message-reference lists (one per API page) and
    ``responses`` maps an id to its raw payload (or an exception). Every
    ``list`` call is recorded in ``calls`` so tests can inspect the query.
    """

    def __init__(self, pages, responses, calls):
        self._pages = pages
        self._responses = responses
        self._calls = calls

    def list(self, **kwargs):
        self._calls.append(kwargs)
        index = int(kwargs.get("pageToken") or 0)
        if index >= len(self._pages):
            return _Result(value={"messages": []})
        page = self._pages[index]
        if isinstance(page, Exception):
            return _Result(error=page)
        value = {"messages": page}
        if index + 1 < len(self._pages):
            value["nextPageToken"] = str(index + 1)
        return _Result(value=value)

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


class _Service:
    def __init__(self, pages, responses, calls):
        self._messages = _Messages(pages, responses, calls)

    def users(self):
        return _Users(self._messages)


class _HttpError(Exception):
    def __init__(self, status, reason="fake"):
        super().__init__(f"HTTP {status} {reason}")
        self.resp = SimpleNamespace(
            status=status, reason=reason, get=lambda key, default=None: default
        )


class _FlakyMessages(_Messages):
    """``get`` that fails the first N times for an id, then succeeds.

    ``failures`` maps an id to a list of exceptions consumed one per call, so a
    test can express "this message 500'd once and then came good" -- the exact
    shape of a transient rate limit or backend blip during a real sweep.
    """

    def __init__(self, pages, responses, calls, failures):
        super().__init__(pages, responses, calls)
        self._failures = {k: list(v) for k, v in failures.items()}

    def get(self, **kwargs):
        pending = self._failures.get(kwargs.get("id"))
        if pending:
            return _Result(error=pending.pop(0))
        return super().get(**kwargs)


class _FlakyService:
    def __init__(self, pages, responses, calls, failures):
        self._messages = _FlakyMessages(pages, responses, calls, failures)

    def users(self):
        return _Users(self._messages)


class SweepTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def _config(self, **overrides) -> Config:
        values = dict(
            database_path=self.root / "sweep.db",
            gmail_credentials_file=self.root / "credentials.json",
            gmail_token_file=self.root / "token.json",
            store_email_body=True,
        )
        values.update(overrides)
        return Config(**values)

    def _source(self, pages, responses, config=None, calls=None) -> GmailSource:
        source = GmailSource(config or self._config())
        source._service = _Service(pages, responses, calls if calls is not None else [])
        return source


class PaginationTests(SweepTestBase):
    def test_sweep_follows_page_tokens(self):
        """Six unread messages spread over three pages are all fetched."""
        pages = [[{"id": "m1"}, {"id": "m2"}], [{"id": "m3"}, {"id": "m4"}],
                 [{"id": "m5"}, {"id": "m6"}]]
        responses = {
            f"m{i}": _raw(f"m{i}", f"Subject {i}", str(1700000000000 + i))
            for i in range(1, 7)
        }
        source = self._source(pages, responses)
        msgs = source.fetch_new()
        self.assertEqual(
            sorted(m.message_id for m in msgs),
            ["m1", "m2", "m3", "m4", "m5", "m6"],
        )
        self.assertEqual(source.last_sweep["pages"], 3)
        self.assertFalse(source.last_sweep["truncated"])

    def test_messages_are_returned_oldest_first(self):
        pages = [[{"id": "new"}, {"id": "old"}]]
        responses = {
            "new": _raw("new", "Newest", "1700000009000"),
            "old": _raw("old", "Oldest", "1700000001000"),
        }
        source = self._source(pages, responses)
        self.assertEqual([m.message_id for m in source.fetch_new()], ["old", "new"])

    def test_backlog_limit_truncates_and_reports(self):
        """A limit smaller than the mailbox stops the sweep and says so."""
        pages = [[{"id": "m1"}, {"id": "m2"}], [{"id": "m3"}, {"id": "m4"}]]
        responses = {
            f"m{i}": _raw(f"m{i}", f"S{i}", str(1700000000000 + i))
            for i in range(1, 5)
        }
        writes = []
        source = self._source(pages, responses, config=self._config())
        source.set_cursor_store(lambda: None, writes.append)

        msgs = source.fetch_new(max_results=2)
        self.assertEqual(len(msgs), 2)
        self.assertTrue(source.last_sweep["truncated"])
        self.assertEqual(source.last_sweep["limit"], 2)
        # A truncated sweep must not advance the high-water mark.
        self.assertEqual(writes, [])
        self.assertIn("truncated", source.health()["detail"])

    def test_failing_later_page_keeps_the_mail_already_listed(self):
        pages = [[{"id": "m1"}], _HttpError(503)]
        responses = {"m1": _raw("m1", "One", "1700000000000")}
        source = self._source(pages, responses)
        msgs = source.fetch_new()
        self.assertEqual([m.message_id for m in msgs], ["m1"])
        self.assertTrue(source.last_sweep["truncated"])

    def test_failing_first_page_is_still_an_error(self):
        source = self._source([_HttpError(503)], {})
        with self.assertRaises(EmailSourceError) as ctx:
            source.fetch_new()
        self.assertTrue(ctx.exception.retryable)

    def test_revoked_token_on_a_later_page_is_not_swallowed(self):
        """A 401 mid-pagination must surface, not degrade to a partial batch."""
        notes = []
        source = self._source([[{"id": "m1"}], _HttpError(401)],
                              {"m1": _raw("m1", "One", "1700000000000")},
                              calls=notes)
        with self.assertRaises(EmailSourceError) as ctx:
            source.fetch_new()
        self.assertFalse(ctx.exception.retryable)
        self.assertIn("auth_expired", str(ctx.exception))


class CursorTests(SweepTestBase):
    def test_backlog_sweep_anchors_the_cursor_on_its_own_instant(self):
        """An unread-only sweep cannot trust the newest message as a mark.

        Read-only access hides mail the user already opened, so "newest message
        I happened to fetch" is not proof that everything older was seen. The
        sweep anchors on the moment it ran instead (minus a small skew margin).
        """
        pages = [[{"id": "m1"}, {"id": "m2"}]]
        responses = {
            "m1": _raw("m1", "One", "1700000000000"),
            "m2": _raw("m2", "Two", "1700000005000"),
        }
        state = {}
        before = int(time.time() * 1000)
        source = self._source(pages, responses)
        source.set_cursor_store(lambda: state.get("c"), lambda v: state.__setitem__("c", v))
        source.fetch_new()
        # The cursor is close to "now", not two years in the past.
        self.assertLessEqual(state["c"], int(time.time() * 1000))
        # Recent, not the two-year-old newest message: at most the skew margin
        # behind the instant the sweep ran.
        self.assertGreaterEqual(
            state["c"], before - EMPTY_SWEEP_BACKDATE_MS - 1000
        )
        self.assertTrue(source.last_sweep["unread_only"])

    def test_incremental_sweep_advances_the_cursor_to_the_newest_message(self):
        """Once the unread filter is gone, the newest message is a true mark."""
        pages = [[{"id": "m1"}, {"id": "m2"}]]
        responses = {
            "m1": _raw("m1", "One", "1700000000000"),
            "m2": _raw("m2", "Two", "1700000005000"),
        }
        state = {"c": 1700000000000}
        source = self._source(pages, responses)
        source.set_cursor_store(lambda: state.get("c"), lambda v: state.__setitem__("c", v))
        source.fetch_new()
        self.assertEqual(state["c"], 1700000005000)
        self.assertFalse(source.last_sweep["unread_only"])

    def test_cursor_makes_the_next_poll_incremental(self):
        calls = []
        pages = [[{"id": "m1"}]]
        responses = {"m1": _raw("m1", "One", "1700000000000")}
        state = {"c": 1700000000000}
        source = self._source(pages, responses, calls=calls)
        source.set_cursor_store(lambda: state.get("c"), lambda v: state.__setitem__("c", v))
        source.fetch_new()
        self.assertEqual(len(calls), 1)
        self.assertIn("after:", calls[0]["q"])
        # One second of overlap, so same-second arrivals cannot be skipped.
        self.assertIn("after:1699999999", calls[0]["q"])
        self.assertTrue(source.last_sweep["incremental"])

    def test_first_sweep_has_no_after_filter(self):
        calls = []
        source = self._source([[{"id": "m1"}]], {"m1": _raw("m1", "One", "1700000000000")},
                              calls=calls)
        source.set_cursor_store(lambda: None, lambda v: None)
        source.fetch_new()
        self.assertNotIn("after:", calls[0]["q"])

    def test_corrupt_cursor_falls_back_to_a_full_sweep(self):
        calls = []
        source = self._source([[{"id": "m1"}]], {"m1": _raw("m1", "One", "1700000000000")},
                              calls=calls)
        source.set_cursor_store(lambda: "not-a-number", lambda v: None)
        source.fetch_new()
        self.assertNotIn("after:", calls[0]["q"])

    def test_cursor_store_errors_never_break_a_sweep(self):
        source = self._source([[{"id": "m1"}]],
                              {"m1": _raw("m1", "One", "1700000000000")})

        def boom(_value):
            raise RuntimeError("disk full")

        source.set_cursor_store(lambda: None, boom)
        self.assertEqual([m.message_id for m in source.fetch_new()], ["m1"])


class NewlyReceivedTests(SweepTestBase):
    """Mail already read on another device must still be seen as "new".

    Read-only scope means the agent can never mark mail as read, so an
    ``is:unread``-only sweep silently drops any message the user opened on
    their phone during the poll interval - and the cursor then advances past it
    for good. Once a cursor exists the incremental sweep is bounded by
    ``after:`` instead of ``is:unread``, which is what "support unread and newly
    received emails" actually requires. Dedup stays exact, so the overlap second
    cannot produce a second alert.
    """

    def _one_message(self, calls=None, config=None, cursor="1700000000000"):
        source = self._source(
            [[{"id": "m1"}]],
            {"m1": _raw("m1", "One", "1700000000000")},
            config=config,
            calls=calls,
        )
        source.set_cursor_store(lambda: cursor, lambda value: None)
        return source

    def test_first_sweep_stays_unread_only(self):
        """A fresh agent must not replay the whole historical Primary tab."""
        calls = []
        source = self._one_message(calls=calls, cursor=None)
        source.fetch_new()
        self.assertIn("is:unread", calls[0]["q"])
        self.assertNotIn("after:", calls[0]["q"])

    def test_steady_state_drops_unread_filter(self):
        """With a cursor, mail read since the last poll is still listed."""
        calls = []
        source = self._one_message(calls=calls)
        source.fetch_new()
        self.assertNotIn("is:unread", calls[0]["q"])
        self.assertIn("-in:chats", calls[0]["q"])
        self.assertIn("category:primary", calls[0]["q"])
        self.assertIn("after:1699999999", calls[0]["q"])
        self.assertFalse(source.last_sweep["unread_only"])

    def test_backlog_sweep_reports_itself_as_unread_only(self):
        """Health output must be honest about what a poll could see."""
        source = self._one_message(cursor=None)
        source.fetch_new()
        self.assertTrue(source.last_sweep["unread_only"])

    def test_unread_only_mode_can_be_restored(self):
        """INCLUDE_READ_NEW=false keeps the old unread-only behaviour."""
        calls = []
        source = self._one_message(
            calls=calls, config=self._config(gmail_include_read_new=False)
        )
        source.fetch_new()
        self.assertIn("is:unread", calls[0]["q"])
        self.assertIn("after:1699999999", calls[0]["q"])

    def test_explicit_query_bypasses_both_defaults(self):
        """A caller-supplied query is still an explicit override."""
        calls = []
        source = self._one_message(calls=calls)
        source.fetch_new(query="label:notifications")
        self.assertEqual(calls[0]["q"], "label:notifications after:1699999999")


class _Mailbox:
    """A tiny model of the two Gmail filters the sweep actually relies on.

    ``is:unread`` hides messages whose ``UNREAD`` label is gone, and
    ``after:<seconds>`` hides anything received on or before that instant.
    Modelling them lets a test reproduce the real failure mode â€” mail read on
    another device *before* the poll that should have caught it â€” instead of
    only asserting the query string, which a hand-written fake cannot verify.
    """

    def __init__(self, messages=None):
        #: Insertion-ordered id -> raw payload. Not sorted by date on purpose:
        #: the real API does not promise an order either.
        self.messages: dict = dict(messages or {})
        self.queries: list = []

    def receive(self, mid: str, subject: str, ms: str) -> None:
        self.messages[mid] = _raw(mid, subject, ms)

    def read_elsewhere(self, mid: str) -> None:
        """The user opens the message on their phone: UNREAD is removed."""
        raw = self.messages[mid]
        raw["labelIds"] = [l for l in raw.get("labelIds", []) if l != "UNREAD"]

    def service(self) -> "_MailboxService":
        return _MailboxService(_MailboxMessages(self), self)


class _MailboxMessages:
    def __init__(self, mailbox: _Mailbox):
        self._mailbox = mailbox

    def list(self, **kwargs):
        query = kwargs.get("q", "") or ""
        self._mailbox.queries.append(query)
        limit = int(kwargs.get("maxResults") or 100)
        unread_only = "is:unread" in query
        after_ms = None
        for token in query.split():
            if token.startswith("after:"):
                after_ms = int(token.split(":", 1)[1]) * 1000
        matches = []
        for mid, raw in self._mailbox.messages.items():
            if unread_only and "UNREAD" not in raw.get("labelIds", []):
                continue
            received = int(raw.get("internalDate", "0"))
            if after_ms is not None and received <= after_ms:
                continue
            matches.append({"id": mid})
        return _Result(value={"messages": matches[:limit]})

    def get(self, **kwargs):
        return _Result(value=self._mailbox.messages.get(kwargs.get("id")))


class _MailboxUsers:
    def __init__(self, messages):
        self._messages = messages

    def messages(self):
        return self._messages

    def getProfile(self, **kwargs):
        return _Result(value={"emailAddress": "me@example.com"})


class _MailboxService:
    def __init__(self, messages, mailbox):
        self._messages = messages
        self._mailbox = mailbox

    def users(self):
        return _MailboxUsers(self._messages)


class ReadMailEndToEndTests(SweepTestBase):
    """"Newly received" must not be narrowed to "still unread at poll time".

    The agent cannot mark mail read, so an ``is:unread``-only sweep drops any
    message the user opened on their phone during the poll interval â€” and the
    cursor then advances past it for good. These tests drive the real
    ``MonitorService`` against a mailbox that applies Gmail's own filters.
    """

    def setUp(self):
        super().setUp()
        #: Gmail's clock, not ours: the cursor may be seeded from wall time.
        self.now_ms = int(time.time() * 1000)

    def _service(self, db_path, mailbox, **overrides):
        config = self._config(database_path=db_path, **overrides)
        config.quiet_hours_start = "00:00"
        config.quiet_hours_end = "00:00"
        source = GmailSource(config)
        source._service = mailbox.service()
        return MonitorService(config, source=source)

    def test_mail_read_elsewhere_before_the_poll_is_still_processed_once(self):
        mailbox = _Mailbox()
        db_path = self.root / "read-once.db"

        # Cycle 1: an empty mailbox establishes the cursor.
        service = self._service(db_path, mailbox)
        try:
            self.assertEqual(service.run_once()["new"], 0)
            self.assertIn("is:unread", mailbox.queries[0])
            self.assertNotIn("after:", mailbox.queries[0])
        finally:
            service.close()

        # Mail arrives, and the user reads it on their phone before our poll.
        mailbox.receive("m1", "Invoice due", str(self.now_ms + 60_000))
        mailbox.read_elsewhere("m1")

        # Cycle 2, in a fresh "process" sharing the same database.
        service2 = self._service(db_path, mailbox)
        try:
            stats = service2.run_once()
            self.assertEqual(stats["new"], 1)
            self.assertEqual(stats["skipped"], 0)
            # Steady state is bounded by ``after:``, not by read state.
            self.assertNotIn("is:unread", mailbox.queries[1])
            self.assertIn("after:", mailbox.queries[1])
            # It really was analysed and stored, not merely counted.
            record = service2.db.get_email("m1")
            self.assertIsNotNone(record)
            self.assertIn("Invoice", record.subject)
            self.assertEqual(len(service2.db.get_notifications(limit=10)), 1)

            # The next poll must not alert on it a second time.
            before = len(service2.db.get_notifications(limit=10))
            stats3 = service2.run_once()
            self.assertEqual(stats3["new"], 0)
            self.assertEqual(stats3["skipped"], 1)
            self.assertEqual(
                len(service2.db.get_notifications(limit=10)), before
            )
        finally:
            service2.close()

    def test_unread_only_mode_reproduces_the_gap_it_is_opted_into(self):
        """Honesty check: INCLUDE_READ_NEW=false really does skip that mail."""
        mailbox = _Mailbox()
        db_path = self.root / "unread-only.db"
        service = self._service(
            db_path, mailbox, gmail_include_read_new=False
        )
        try:
            service.run_once()
            mailbox.receive("m1", "Invoice due", str(self.now_ms + 60_000))
            mailbox.read_elsewhere("m1")
            self.assertEqual(service.run_once()["new"], 0)
            self.assertIn("is:unread", mailbox.queries[1])
        finally:
            service.close()

    def test_historical_read_mail_never_surfaces_on_a_later_poll(self):
        """The cursor is only a high-water mark, not a licence to replay."""
        mailbox = _Mailbox()
        # Old mail the user already read long ago: it must never be swept.
        mailbox.receive("old1", "Old read mail", str(self.now_ms - 30 * 86_400_000))
        mailbox.receive("old2", "Older read mail", str(self.now_ms - 90 * 86_400_000))
        mailbox.read_elsewhere("old1")
        mailbox.read_elsewhere("old2")
        mailbox.receive("unread-old", "Old unread mail", str(self.now_ms - 40 * 86_400_000))

        db_path = self.root / "no-replay.db"
        service = self._service(db_path, mailbox)
        try:
            # The backlog sweep takes the unread one and leaves the read ones.
            self.assertEqual(service.run_once()["new"], 1)

            mailbox.receive("m1", "New arrival", str(self.now_ms + 60_000))
            self.assertEqual(service.run_once()["new"], 1)
            self.assertEqual(service.run_once()["new"], 0)
            self.assertIsNotNone(service.db.get_email("m1"))
            self.assertIsNone(service.db.get_email("old1"))
            self.assertIsNone(service.db.get_email("old2"))
        finally:
            service.close()


class SchedulerCursorWiringTests(SweepTestBase):
    """The scheduler must persist the cursor in SQLite, so a restart resumes."""

    def setUp(self):
        super().setUp()
        self.now_ms = int(time.time() * 1000)

    def _service(self, db_path, calls):
        config = self._config(database_path=db_path)
        config.quiet_hours_start = "00:00"
        config.quiet_hours_end = "00:00"
        source = GmailSource(config)
        pages = [[{"id": "m1"}, {"id": "m2"}]]
        responses = {
            "m1": _raw("m1", "One", str(self.now_ms - 2_000)),
            "m2": _raw("m2", "Two", str(self.now_ms)),
        }
        source._service = _Service(pages, responses, calls)
        return MonitorService(config, source=source)

    def test_cursor_survives_a_restart_and_makes_the_next_run_incremental(self):
        db_path = self.root / "restart.db"
        calls = []
        service = self._service(db_path, calls)
        try:
            stats = service.run_once()
            self.assertEqual(stats["fetched"], 2)
            persisted = int(service.db.get_state(STATE_MAIL_CURSOR))
        finally:
            service.close()
        # Anchored at the sweep instant (minus a skew margin), not at the
        # older newest message.
        self.assertGreaterEqual(
            persisted, self.now_ms - EMPTY_SWEEP_BACKDATE_MS - 1000
        )

        # A fresh process: the same database, a new source instance.
        calls2 = []
        service2 = self._service(db_path, calls2)
        try:
            service2.run_once()
        finally:
            service2.close()
        self.assertEqual(len(calls2), 1)
        self.assertIn(f"after:{persisted // 1000 - 1}", calls2[0]["q"])


class SweepConfigTests(unittest.TestCase):
    def _cfg(self, **kw) -> Config:
        return Config(**kw)

    def test_defaults_are_sane(self):
        cfg = self._cfg()
        self.assertGreaterEqual(cfg.gmail_backlog_limit, 1)
        self.assertTrue(1 <= cfg.gmail_page_size <= 500)
        # "Newly received" must not be narrowed to "still unread at poll time".
        self.assertTrue(cfg.gmail_include_read_new)
        cfg.validate()

    def test_zero_backlog_limit_is_rejected(self):
        with self.assertRaises(ConfigError):
            self._cfg(gmail_backlog_limit=0).validate()

    def test_page_size_out_of_range_is_rejected(self):
        with self.assertRaises(ConfigError):
            self._cfg(gmail_page_size=0).validate()
        with self.assertRaises(ConfigError):
            self._cfg(gmail_page_size=999).validate()


class IncludeReadNewConfigTests(unittest.TestCase):
    """INCLUDE_READ_NEW must be readable from the environment."""

    def setUp(self):
        self._saved = os.environ.pop("INCLUDE_READ_NEW", None)

    def tearDown(self):
        os.environ.pop("INCLUDE_READ_NEW", None)
        if self._saved is not None:
            os.environ["INCLUDE_READ_NEW"] = self._saved

    def test_default_is_on(self):
        self.assertTrue(Config.from_env().gmail_include_read_new)

    def test_env_can_turn_it_off(self):
        os.environ["INCLUDE_READ_NEW"] = "false"
        self.assertFalse(Config.from_env().gmail_include_read_new)

    def test_env_can_turn_it_on_explicitly(self):
        os.environ["INCLUDE_READ_NEW"] = "true"
        self.assertTrue(Config.from_env().gmail_include_read_new)


class PartialFetchFailureTests(SweepTestBase):
    """A message whose ``get`` fails transiently must not be skipped forever.

    ``_fetch_message`` swallows retryable per-message failures and returns
    ``None``. That is right -- one bad message must not abort the sweep -- but
    ``fetch_new`` must not then advance the cursor past it. The agent is
    read-only, so it can never mark anything unread again: a cursor that moves
    past an unfetched message is permanent data loss, silently.
    """

    def _source(self, refs, responses, state, calls=None, failures=None):
        """A GmailSource over one page of refs, with a cursor stored in ``state``."""
        calls = calls if calls is not None else []
        source = GmailSource(self._config())
        if failures:
            source._service = _FlakyService([refs], responses, calls, failures)
        else:
            source._service = _Service([refs], responses, calls)
        source.set_cursor_store(
            lambda: state.get("c"), lambda v: state.__setitem__("c", v)
        )
        return source

    @staticmethod
    def _refs(count, ms):
        return [
            {"id": f"m{i}", "threadId": f"m{i}", "internalDate": str(ms)}
            for i in range(1, count + 1)
        ]

    def test_sweep_does_not_advance_the_cursor_past_a_failed_message(self):
        """The core guarantee: an unfetched message keeps its place."""
        now = int(time.time() * 1000)
        state = {"c": now - 60_000}
        refs = self._refs(3, now)
        responses = {
            "m1": _raw("m1", "One", str(now)),
            "m2": _HttpError(500, "backend error"),
            "m3": _raw("m3", "Three", str(now)),
        }
        source = self._source(refs, responses, state)

        got = source.fetch_new(max_results=10)
        self.assertEqual(sorted(m.message_id for m in got), ["m1", "m3"])
        sweep = source.last_sweep
        self.assertEqual(sweep["unreachable"], 1)
        self.assertTrue(sweep["cursor_held"])
        self.assertEqual(state["c"], now - 60_000,
                         "cursor advanced past a message that was never fetched")

    def test_the_failed_message_is_retried_within_the_same_sweep(self):
        """A transient blip is recovered in-sweep, so the cursor still moves."""
        now = int(time.time() * 1000)
        state = {"c": now - 60_000}
        refs = self._refs(2, now)
        responses = {
            "m1": _raw("m1", "One", str(now)),
            "m2": _raw("m2", "Two", str(now)),
        }
        source = self._source(
            refs, responses, state, failures={"m2": [_HttpError(500, "boom")]}
        )

        got = source.fetch_new(max_results=10)
        self.assertEqual(sorted(m.message_id for m in got), ["m1", "m2"])
        self.assertEqual(source.last_sweep["unreachable"], 0)
        self.assertNotEqual(state["c"], now - 60_000)

    def test_an_unread_only_sweep_holds_the_cursor_too(self):
        """The backdated anchor must not leak past an unfetched message."""
        now = int(time.time() * 1000)
        state = {"c": now - 86_400_000}
        refs = self._refs(2, now - 3_600_000)
        responses = {
            "m1": _raw("m1", "One", str(now - 3_600_000)),
            "m2": _HttpError(503, "unavailable"),
        }
        source = self._source(refs, responses, state)

        got = source.fetch_new(max_results=10)
        self.assertEqual([m.message_id for m in got], ["m1"])
        self.assertTrue(source.last_sweep["cursor_held"])
        self.assertEqual(state["c"], now - 86_400_000)

    def test_a_permanently_broken_message_does_not_wedge_the_agent_forever(self):
        """Holding the cursor is right, but it must not be infinite."""
        now = int(time.time() * 1000)
        state = {"c": now - 60_000}
        refs = self._refs(2, now)
        responses = {
            "m1": _raw("m1", "One", str(now)),
            "m2": _HttpError(500, "always broken"),
        }
        source = self._source(refs, responses, state)

        for _ in range(MAX_CURSOR_STALL_SWEEPS):
            source.fetch_new(max_results=10)
            self.assertEqual(state["c"], now - 60_000)

        # One sweep past the limit: the cursor is released, loudly, so a
        # 24/7 agent can still see mail that arrives tomorrow.
        source.fetch_new(max_results=10)
        self.assertNotEqual(state["c"], now - 60_000)
        self.assertGreater(source.last_sweep["stalled_sweeps"],
                           MAX_CURSOR_STALL_SWEEPS)

    def test_a_clean_sweep_still_advances_the_cursor(self):
        """The hold must not become a permanent refusal to make progress."""
        now = int(time.time() * 1000)
        state = {"c": now - 60_000}
        refs = self._refs(2, now)
        responses = {f"m{i}": _raw(f"m{i}", f"S{i}", str(now)) for i in (1, 2)}
        source = self._source(refs, responses, state)

        source.fetch_new(max_results=10)
        self.assertNotEqual(state["c"], now - 60_000)
        self.assertFalse(source.last_sweep["cursor_held"])

    def test_health_reports_a_held_cursor(self):
        """A held cursor is a data-loss risk and must be visible offline."""
        now = int(time.time() * 1000)
        state = {"c": now - 60_000}
        refs = self._refs(2, now)
        responses = {
            "m1": _raw("m1", "One", str(now)),
            "m2": _HttpError(500, "boom"),
        }
        source = self._source(refs, responses, state)
        source.fetch_new(max_results=10)

        health = source.health()
        self.assertTrue(health["ok"])
        self.assertIn("CURSOR HELD", health["detail"])


if __name__ == "__main__":
    unittest.main()

