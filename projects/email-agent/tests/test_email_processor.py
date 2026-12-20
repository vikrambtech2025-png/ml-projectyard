"""Email parsing, HTML stripping, and deduplication."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import Database  # noqa: E402
from email_processor import (  # noqa: E402
    EmailProcessor,
    build_sample_message,
    extract_anchors,
    parse_gmail_message,
    strip_html,
)
from mock_data import mock_gmail_raw_message, mock_messages  # noqa: E402


class ParserTests(unittest.TestCase):
    def test_parse_gmail_raw(self):
        msg = parse_gmail_message(mock_gmail_raw_message())
        self.assertEqual(msg.message_id, "raw-1")
        self.assertEqual(msg.sender_email, "programs@learn.example")
        self.assertIn("Free certification program", msg.subject)
        self.assertIn("Deadline: 2026-10-30", msg.body)
        self.assertTrue(msg.has_attachments)
        self.assertEqual(msg.attachment_names, ["syllabus.pdf"])
        self.assertTrue(msg.received_at.startswith("2026-10-19"))

    @staticmethod
    def _raw_with_dates(internal_date, date_header):
        """A minimal Gmail payload with control over both timestamp sources."""
        import base64

        data = base64.urlsafe_b64encode(b"Hello.").decode("ascii")
        headers = [
            {"name": "From", "value": "A <a@x.com>"},
            {"name": "Subject", "value": "S"},
        ]
        if date_header:
            headers.append({"name": "Date", "value": date_header})
        raw = {
            "id": "ts-1",
            "threadId": "t-ts",
            "snippet": "",
            "payload": {
                "mimeType": "text/plain",
                "headers": headers,
                "body": {"data": data},
            },
        }
        if internal_date:
            raw["internalDate"] = internal_date
        return raw

    def test_received_at_is_the_server_arrival_time_not_the_senders_date_header(self):
        # Regression (bug #27): received_at preferred the Date header, which
        # the SENDER writes - so "Date: Fri, 01 Jan 2099" pinned that email to
        # the top of the dashboard (ORDER BY received_at DESC) forever, and a
        # Date of 1970 buried it. Gmail's internalDate is the arrival time its
        # servers assigned and cannot be spoofed by the sender.
        from datetime import datetime, timezone

        msg = parse_gmail_message(
            self._raw_with_dates("1761000000000", "Fri, 01 Jan 2099 00:00:00 +0000")
        )
        expected = (
            datetime.fromtimestamp(1761000000, tz=timezone.utc)
            .replace(microsecond=0)
            .isoformat()
        )
        self.assertEqual(msg.received_at, expected)
        self.assertNotIn("2099", msg.received_at)

    def test_date_header_still_fills_in_when_internal_date_is_missing(self):
        msg = parse_gmail_message(
            self._raw_with_dates(None, "Sun, 19 Oct 2026 09:00:00 +0000")
        )
        self.assertTrue(
            msg.received_at.startswith("2026-10-19T09:00:00"), msg.received_at
        )

    def test_re_delivery_under_a_fresh_id_keeps_its_content_hash(self):
        # The content hash is the second line of duplicate defence for a
        # message redelivered under a fresh id: the arrival time
        # (internalDate) changes, but the headers do not - so the hash must
        # rest on the sender's claimed send time, not on arrival, or the
        # defence dies with bug #27's fix.
        first = parse_gmail_message(
            self._raw_with_dates("1761000000000", "Sun, 19 Oct 2026 09:00:00 +0000")
        )
        second = parse_gmail_message(
            self._raw_with_dates("1761999999000", "Sun, 19 Oct 2026 09:00:00 +0000")
        )
        self.assertNotEqual(first.received_at, second.received_at)
        self.assertEqual(first.content_hash, second.content_hash)

    def test_strip_html_is_safe_text(self):
        raw = "<script>alert('x')</script><p>Hello <b>world</b></p>"
        cleaned = strip_html(raw)
        self.assertIn("Hello", cleaned)
        self.assertIn("world", cleaned)
        self.assertNotIn("<", cleaned)
        self.assertNotIn("alert", cleaned)

    def test_content_hash_is_stable(self):
        m = build_sample_message(
            message_id="x", sender="A <a@x.com>", subject="Hi", body="Body",
            date="2026-10-19T09:00:00+00:00",
        )
        self.assertEqual(m.content_hash, m.content_hash)
        self.assertEqual(len(m.content_hash), 32)


class AnchorExtractionTests(unittest.TestCase):
    """``href`` must survive long enough for the phishing rules to inspect it.

    ``strip_html`` keeps the anchor's text and discards the destination; these
    tests pin the extraction step that runs *before* that.
    """

    def test_destination_and_displayed_text_are_both_kept(self):
        anchors = extract_anchors(
            '<a href="http://evil.example/x">https://paypal.com/login</a>'
        )
        self.assertEqual(anchors, [("http://evil.example/x", "https://paypal.com/login")])

    def test_single_quoted_and_unquoted_hrefs(self):
        self.assertEqual(
            extract_anchors("<a href='http://a.example/1'>one</a>"),
            [("http://a.example/1", "one")],
        )
        self.assertEqual(
            extract_anchors("<a href=http://b.example/2>two</a>"),
            [("http://b.example/2", "two")],
        )

    def test_entities_in_href_and_text_are_decoded(self):
        anchors = extract_anchors(
            '<a href="http://e.example/p?a=1&amp;b=2">A &amp; B</a>'
        )
        self.assertEqual(anchors, [("http://e.example/p?a=1&b=2", "A & B")])

    def test_nested_markup_inside_anchor_text_is_flattened(self):
        anchors = extract_anchors(
            '<a href="http://n.example/"><b>Click</b> here</a>'
        )
        self.assertEqual(anchors, [("http://n.example/", "Click here")])

    def test_anchor_without_href_is_ignored(self):
        self.assertEqual(extract_anchors('<a name="top">jump</a>'), [])

    def test_empty_and_absent_html_yield_nothing(self):
        self.assertEqual(extract_anchors(""), [])
        self.assertEqual(extract_anchors("<p>no links</p>"), [])

    def test_script_content_is_not_treated_as_links(self):
        anchors = extract_anchors(
            '<script>var x = \'<a href="http://198.51.100.23/x">y</a>\';</script>'
            '<a href="http://real.example/">real</a>'
        )
        self.assertEqual(anchors, [("http://real.example/", "real")])

    def test_extraction_is_bounded(self):
        many = "".join(
            f'<a href="http://h{i}.example/{i}">t{i}</a>' for i in range(200)
        )
        self.assertEqual(len(extract_anchors(many)), 50)

    def test_malformed_html_never_raises(self):
        # Unclosed quote, stray brackets, truncated tag: still no exception.
        for snippet in (
            '<a href="http://x.example/"',
            '<a href="http://y.example/">text',
            "<<a href=http://z.example/>",
            '<A HREF="http://CAPS.example/">x</A>',
        ):
            extract_anchors(snippet)  # must not raise

    def test_parse_gmail_message_carries_anchors_onto_the_message(self):
        import base64

        html = '<p><a href="http://198.51.100.23/doc">View document</a></p>'
        raw = {
            "id": "a-1",
            "threadId": "t-a",
            "internalDate": "1761000000000",
            "snippet": "",
            "payload": {
                "mimeType": "text/html",
                "headers": [
                    {"name": "From", "value": "A <a@x.com>"},
                    {"name": "Subject", "value": "S"},
                    {"name": "Date", "value": "Mon, 20 Oct 2025 10:00:00 +0000"},
                ],
                "body": {
                    "data": base64.urlsafe_b64encode(html.encode("utf-8")).decode("ascii")
                },
            },
        }
        msg = parse_gmail_message(raw)
        self.assertEqual(msg.links, [("http://198.51.100.23/doc", "View document")])
        self.assertEqual(msg.link_targets, ["http://198.51.100.23/doc"])
        # The plain-text body the user reads still contains only the text.
        self.assertNotIn("href", msg.body)
        self.assertIn("View document", msg.body)

    def test_plain_text_message_has_no_links(self):
        m = build_sample_message(
            message_id="pt", sender="A <a@x.com>", subject="Hi",
            body="See http://plain.example/ for details.",
        )
        self.assertEqual(m.links, [])
        self.assertEqual(m.link_targets, [])


def _latin1_message(text: str, charset: str = "ISO-8859-1") -> dict:
    """A Gmail payload whose body is encoded in the charset it declares."""
    import base64

    data = base64.urlsafe_b64encode(text.encode(charset)).decode("ascii")
    return {
        "id": "m-enc",
        "threadId": "t-enc",
        "internalDate": "1761000000000",
        "snippet": "",
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": "René <rene@example.com>"},
                {"name": "Subject", "value": "Café meeting"},
                {"name": "Date", "value": "Mon, 20 Oct 2025 10:00:00 +0000"},
                {"name": "Content-Type",
                 "value": 'text/plain; charset="%s"' % charset},
            ],
            "body": {"data": data},
        },
    }


class CharsetTests(unittest.TestCase):
    """The parser must honour the charset a MIME part declares.

    Gmail base64url-encodes the body in whatever charset the *sender* used.
    Decoding every body as UTF-8 turns any ISO-8859-1/Windows-1252 email into
    mojibake, which then poisons the summary the user actually reads and the
    text the urgency rules match against.
    """

    def test_iso_8859_1_body_decodes_correctly(self):
        text = "Bonjour, le café ouvre à 9h. Voilà le devis. Cordialement, René"
        msg = parse_gmail_message(_latin1_message(text))
        self.assertNotIn("\ufffd", msg.body)
        self.assertEqual(msg.body, text)
        self.assertIn("café", msg.body)

    def test_windows_1252_body_decodes_correctly(self):
        # Windows-1252 has smart quotes/dashes in 0x80-0x9F, which ISO-8859-1
        # maps to C1 controls; a real Outlook message uses these constantly.
        text = "Le devis — « café » coûte 5 €. René"
        msg = parse_gmail_message(_latin1_message(text, "Windows-1252"))
        self.assertNotIn("\ufffd", msg.body)
        self.assertEqual(msg.body, text)

    def test_headers_are_left_alone(self):
        """Gmail already decodes header encoding; we must not double-decode."""
        msg = parse_gmail_message(_latin1_message("plain ascii body"))
        self.assertEqual(msg.subject, "Café meeting")
        self.assertEqual(msg.sender_name, "René")

    def test_missing_charset_falls_back_to_utf_8(self):
        raw = _latin1_message("ascii only")
        del raw["payload"]["headers"][3]
        msg = parse_gmail_message(raw)
        self.assertEqual(msg.body, "ascii only")

    def test_bogus_charset_never_raises(self):
        """An attacker-controlled charset name must not break the sweep."""
        raw = _latin1_message("hello", "utf-8")
        raw["payload"]["headers"][3] = {
            "name": "Content-Type",
            "value": 'text/plain; charset="x-evil-not-a-codec"',
        }
        # The bytes are UTF-8 here, so the fallback still recovers the text.
        msg = parse_gmail_message(raw)
        self.assertEqual(msg.body, "hello")

    def test_undecodable_bytes_do_not_wedge_the_sweep(self):
        """Bytes that no declared codec accepts still yield text, not a raise."""
        import base64

        raw = _latin1_message("x")
        raw["payload"]["body"]["data"] = base64.urlsafe_b64encode(
            b"\xff\xfe\x00 valid ascii tail"
        ).decode("ascii")
        msg = parse_gmail_message(raw)
        self.assertIn("valid ascii tail", msg.body)

    def test_multipart_alternative_uses_the_part_charset(self):
        import base64

        text = "Café — 5 €"
        data = base64.urlsafe_b64encode(text.encode("Windows-1252")).decode("ascii")
        raw = {
            "id": "m-mp",
            "threadId": "t-mp",
            "internalDate": "1761000000000",
            "payload": {
                "mimeType": "multipart/alternative",
                "headers": [
                    {"name": "From", "value": "a@example.com"},
                    {"name": "Subject", "value": "Hi"},
                ],
                "parts": [
                    {
                        "mimeType": "text/plain",
                        "headers": [
                            {"name": "Content-Type",
                             "value": 'text/plain; charset="Windows-1252"'}
                        ],
                        "body": {"data": data},
                    }
                ],
            },
        }
        msg = parse_gmail_message(raw)
        self.assertEqual(msg.body, text)


class DedupTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.proc = EmailProcessor(self.db)

    def tearDown(self):
        self.db.close()

    def test_filter_new_removes_duplicates(self):
        messages = mock_messages()
        first = self.proc.filter_new(messages)
        self.assertEqual(len(first), len(messages))

        # Simulate a restart: brand-new source object, same database.
        from database import EmailRecord

        for m in first:
            self.db.save_email(
                EmailRecord(message_id=m.message_id, content_hash=m.content_hash)
            )
        second = self.proc.filter_new(messages)
        self.assertEqual(second, [])

    def test_duplicate_content_detected(self):
        from database import EmailRecord

        m = build_sample_message(
            message_id="a", sender="A <a@x.com>", subject="S", body="B",
            date="2026-10-19T09:00:00+00:00",
        )
        self.db.save_email(EmailRecord(message_id="a", content_hash=m.content_hash))
        clone = build_sample_message(
            message_id="b", sender="A <a@x.com>", subject="S", body="B",
            date="2026-10-19T09:00:00+00:00",
        )
        self.assertTrue(self.proc.is_duplicate(clone))


if __name__ == "__main__":
    unittest.main()
