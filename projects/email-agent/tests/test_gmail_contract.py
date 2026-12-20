"""Contract tests against the REAL ``googleapiclient`` library.

Every other Gmail test fakes the service object, which proves the *agent's*
logic but not that the parameters it passes are the ones the real Gmail client
expects. A misspelled keyword (``max_results`` instead of ``maxResults``) or a
wrong resource path would compile, pass the fakes, and only blow up the first
time the user authorizes a real inbox.

These tests build an actual ``googleapiclient`` Gmail service and drive it with
a stub HTTP transport that records the requests it receives. There is **no
network and no OAuth**: ``build(...)`` uses the copy of the Gmail discovery
document bundled with the library, and all traffic is captured by the stub.

The whole module skips cleanly when the Google client libraries are absent, so
the default (dependency-free) test run is unaffected.
"""

import base64
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import Config  # noqa: E402
from email_client import (  # noqa: E402
    EMPTY_SWEEP_BACKDATE_MS,
    EmailSourceError,
    GmailSource,
)

try:  # pragma: no cover - exercised by presence/absence of optional deps
    import httplib2  # noqa: F401
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError  # noqa: F401

    GOOGLE_AVAILABLE = True
except Exception:  # pragma: no cover - depends on environment
    GOOGLE_AVAILABLE = False


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii")


def _raw_message(mid: str, subject: str, internal_ms: int) -> dict:
    """A minimal but realistic ``messages.get`` payload."""
    return {
        "id": mid,
        "threadId": mid,
        "snippet": f"snippet for {subject}",
        "internalDate": str(internal_ms),
        "labelIds": ["UNREAD", "INBOX"],
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": "Alice <alice@example.com>"},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": "Mon, 20 Oct 2025 10:00:00 +0000"},
            ],
            "body": {"data": _b64("hello body")},
        },
    }


class RecordingHttp:
    """A stub ``httplib2.Http`` that answers Gmail routes and records calls."""

    def __init__(self, list_pages, messages, profile=None):
        self.requests = []  # every (uri, method) the client actually issued
        self._list_pages = list(list_pages)
        self._messages = dict(messages)
        self._profile = profile or {"emailAddress": "reader@example.com"}

    # -- helpers -------------------------------------------------------- #
    @staticmethod
    def _json(payload, status=200):
        import httplib2

        resp = httplib2.Response(
            {"status": status, "reason": "OK", "content-type": "application/json"}
        )
        return resp, json.dumps(payload).encode("utf-8")

    def _list(self, query):
        token = query.get("pageToken", [None])[0]
        index = int(token) if token else 0
        payload = {"messages": self._list_pages[index]} if index < len(
            self._list_pages
        ) else {"messages": []}
        if index + 1 < len(self._list_pages):
            payload["nextPageToken"] = str(index + 1)
        return self._json(payload)

    # -- httplib2 interface --------------------------------------------- #
    def request(self, uri, method="GET", body=None, headers=None, **kwargs):
        self.requests.append({"uri": uri, "method": method})
        parsed = urlparse(uri)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path.endswith("/profile"):
            return self._json(self._profile)
        if path.endswith("/messages"):
            return self._list(query)
        if "/messages/" in path:
            mid = path.rsplit("/", 1)[-1]
            if mid in self._messages:
                return self._json(self._messages[mid])
            return self._json({"error": "not found"}, status=404)
        return self._json({"error": "unexpected route"}, status=404)


@unittest.skipUnless(GOOGLE_AVAILABLE, "Google client libraries not installed")
class GmailContractBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def _config(self, **overrides) -> Config:
        values = dict(
            database_path=self.root / "contract.db",
            gmail_credentials_file=self.root / "credentials.json",
            gmail_token_file=self.root / "token.json",
        )
        values.update(overrides)
        return Config(**values)

    def _source(self, http, config=None) -> GmailSource:
        """A GmailSource wired to a real Gmail client over the stub transport."""
        source = GmailSource(config or self._config())
        # Inject the real service so the OAuth flow (and its browser prompt) is
        # never entered; every request below is still built by googleapiclient.
        source._service = build(
            "gmail", "v1", http=http, cache_discovery=False, static_discovery=True
        )
        return source

    def _request_paths(self, http):
        return [urlparse(r["uri"]).path for r in http.requests]

    def _request_query(self, http, index):
        return parse_qs(urlparse(http.requests[index]["uri"]).query)


class ListContractTests(GmailContractBase):
    def test_list_uses_the_real_parameter_names(self):
        """The exact query our code builds is accepted by the real client."""
        http = RecordingHttp([[{"id": "m1"}]], {"m1": _raw_message("m1", "Hi", 1)})
        source = self._source(http)
        refs, truncated, pages = source._list_refs("is:unread", 5)

        self.assertEqual([r["id"] for r in refs], ["m1"])
        self.assertFalse(truncated)
        self.assertEqual(pages, 1)
        self.assertEqual(self._request_paths(http), ["/gmail/v1/users/me/messages"])
        query = self._request_query(http, 0)
        self.assertEqual(query["q"], ["is:unread"])
        self.assertEqual(query["maxResults"], ["5"])
        self.assertNotIn("pageToken", query)

    def test_pagination_sends_the_page_token(self):
        http = RecordingHttp(
            [[{"id": "m1"}], [{"id": "m2"}]],
            {"m1": _raw_message("m1", "One", 1), "m2": _raw_message("m2", "Two", 2)},
        )
        source = self._source(http)
        refs, _, pages = source._list_refs("is:unread", 10)

        self.assertEqual([r["id"] for r in refs], ["m1", "m2"])
        self.assertEqual(pages, 2)
        self.assertEqual(self._request_query(http, 1)["pageToken"], ["1"])

    def test_message_get_requests_full_format(self):
        http = RecordingHttp([], {"m1": _raw_message("m1", "One", 1)})
        source = self._source(http)
        service = source._get_service()
        raw = source._fetch_message(service, "m1")

        self.assertEqual(raw["id"], "m1")
        self.assertEqual(
            self._request_paths(http), ["/gmail/v1/users/me/messages/m1"]
        )
        self.assertEqual(self._request_query(http, 0)["format"], ["full"])

    def test_profile_endpoint_is_used_for_health(self):
        http = RecordingHttp([], {}, profile={"emailAddress": "me@example.com"})
        source = self._source(http)
        health = source.health()

        self.assertTrue(health["ok"])
        self.assertIn("me@example.com", health["detail"])
        self.assertEqual(self._request_paths(http), ["/gmail/v1/users/me/profile"])


class FullSweepContractTests(GmailContractBase):
    def test_fetch_new_round_trips_through_the_real_client(self):
        http = RecordingHttp(
            [[{"id": "m1"}, {"id": "m2"}]],
            {
                "m1": _raw_message("m1", "Older", 1_700_000_000_000),
                "m2": _raw_message("m2", "Newer", 1_700_000_009_000),
            },
        )
        writes = []
        source = self._source(http)
        source.set_cursor_store(lambda: None, writes.append)

        messages = source.fetch_new()

        self.assertEqual([m.subject for m in messages], ["Older", "Newer"])
        self.assertEqual(
            self._request_paths(http),
            [
                "/gmail/v1/users/me/messages",
                "/gmail/v1/users/me/messages/m1",
                "/gmail/v1/users/me/messages/m2",
            ],
        )
        # The high-water mark advances to the instant the sweep ran: this was an
        # unread-only backlog sweep, which cannot treat the newest message it
        # found (Nov 2023) as proof that everything older was seen.
        self.assertEqual(len(writes), 1)
        self.assertGreaterEqual(
            writes[0], int(time.time() * 1000) - EMPTY_SWEEP_BACKDATE_MS - 10_000
        )
        self.assertGreater(writes[0], 1_700_000_009_000)

    def test_revoked_token_surfaces_as_non_retryable(self):
        """A real googleapiclient HttpError(401) maps to an auth failure."""

        class AuthFailHttp(RecordingHttp):
            def request(self, uri, method="GET", body=None, headers=None, **kw):
                self.requests.append({"uri": uri, "method": method})
                import httplib2

                resp = httplib2.Response(
                    {"status": 401, "reason": "Unauthorized",
                     "content-type": "application/json"}
                )
                return resp, json.dumps({"error": {"code": 401}}).encode("utf-8")

        source = self._source(AuthFailHttp([], {}))
        with self.assertRaises(EmailSourceError) as ctx:
            source.fetch_new()
        self.assertFalse(ctx.exception.retryable)
        self.assertIn("auth_expired", str(ctx.exception))


class ContractHasTeethTests(GmailContractBase):
    """Prove the contract tests would actually catch a wrong parameter name.

    If this stops raising, the real client no longer validates keyword
    arguments and the assertions above are worth much less.
    """

    def test_unknown_keyword_is_rejected_by_the_real_client(self):
        http = RecordingHttp([], {})
        source = self._source(http)
        with self.assertRaises(TypeError):
            source._get_service().users().messages().list(
                userId="me", max_results=1
            )


if __name__ == "__main__":
    unittest.main()
