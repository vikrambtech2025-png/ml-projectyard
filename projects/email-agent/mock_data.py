"""Mock email data for offline development and tests.

These messages are entirely fictional. They exist so the pipeline can be
exercised end-to-end with **no credentials and no network access**.
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from email_processor import EmailMessage, build_sample_message

_NOW = datetime(2026, 10, 19, 9, 0, tzinfo=timezone.utc)


def _d(**kw) -> str:
    return (_NOW + timedelta(**kw)).replace(microsecond=0).isoformat()


def mock_messages() -> List[EmailMessage]:
    """A representative inbox: urgent, important, normal, promo, phishing."""
    return [
        build_sample_message(
            message_id="m-urgent-1",
            sender="Placement Cell <placement@college.edu>",
            subject="URGENT: Final registration closes TODAY at 5 PM",
            body=(
                "Dear student, this is a final reminder. The internship "
                "registration window closes today at 5:00 PM. Action required: "
                "submit your resume via the portal before the deadline. "
                "Please confirm your participation."
            ),
            date=_d(minutes=-10),
        ),
        build_sample_message(
            message_id="m-important-1",
            sender="Dr. Rao <rao@college.edu>",
            subject="Meeting request: project review on 25 October 2026",
            body=(
                "Hello, I would like to schedule our project review meeting on "
                "25 October 2026 at 3 PM. Please RSVP. Agenda: progress and "
                "next steps."
            ),
            date=_d(hours=-2),
        ),
        build_sample_message(
            message_id="m-invoice-1",
            sender="CloudHost Billing <billing@cloudhost.example>",
            subject="Invoice #INV-2291 due 2026-11-01",
            body=(
                "Your invoice INV-2291 for 499 INR is due on 2026-11-01. "
                "Log in to view the invoice."
            ),
            date=_d(hours=-5),
        ),
        build_sample_message(
            message_id="m-promo-1",
            sender="Free Learning <news@freelearn.example>",
            subject="Free webinar: Intro to Machine Learning (no cost)",
            body=(
                "Join our free webinar on 22 October 2026. This free "
                "certification program includes a completion certificate. "
                "Unsubscribe from these emails at any time."
            ),
            date=_d(hours=-8),
        ),
        build_sample_message(
            message_id="m-phish-1",
            sender="PayPal Security <security@paypa1-verify.top>",
            subject="Verify your account immediately or it will be suspended",
            body=(
                "Urgent! Your account will be suspended. Click here to verify "
                "your account: http://192.168.10.5/login and confirm your "
                "password and OTP right away."
            ),
            date=_d(minutes=-30),
        ),
        build_sample_message(
            message_id="m-normal-1",
            sender="Newsletter <digest@technews.example>",
            subject="Weekly tech roundup #42",
            body="Here is your weekly roundup of technology news and links.",
            date=_d(days=-1),
        ),
    ]


def mock_gmail_raw_message() -> Dict[str, Any]:
    """A Gmail API-style payload, for testing parse_gmail_message()."""
    body_text = "Free certification program for students. Deadline: 2026-10-30."
    encoded = (
        base64.urlsafe_b64encode(body_text.encode("utf-8")).decode("ascii").rstrip("=")
    )
    internal_ms = str(int(_NOW.timestamp() * 1000))
    return {
        "id": "raw-1",
        "threadId": "raw-thread-1",
        "labelIds": ["UNREAD", "INBOX"],
        "snippet": "Free certification program for students. Deadline: 2026-10-30.",
        "internalDate": internal_ms,
        "payload": {
            "mimeType": "multipart/mixed",
            "headers": [
                {"name": "From", "value": "Programs <programs@learn.example>"},
                {"name": "Subject", "value": "Free certification program"},
                {"name": "Date", "value": "Sun, 19 Oct 2026 09:00:00 +0000"},
            ],
            "parts": [
                {
                    "mimeType": "text/plain",
                    "filename": "",
                    "body": {"data": encoded, "size": len(body_text)},
                },
                {
                    "mimeType": "application/pdf",
                    "filename": "syllabus.pdf",
                    "body": {"attachmentId": "att-1", "size": 1024},
                },
            ],
        },
    }
