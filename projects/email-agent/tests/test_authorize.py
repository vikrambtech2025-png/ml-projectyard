"""Gmail consent verification and least-privilege scope enforcement.

The agent asks Gmail for exactly one scope (``gmail.readonly``). These tests pin
the guarantee that a cached token which grants *more* than that is detected and
refused, before any monitoring trusts it - and that the isolated consent step
(``python scheduler.py --authorize``) reports the truth without a browser, the
network, or a real key.

Everything here is offline: ``GmailSource._authenticate`` is stubbed, and the
token/credential files live in a temporary directory.
"""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import scheduler  # noqa: E402
from config import GMAIL_READONLY_SCOPE, Config  # noqa: E402
from email_client import (  # noqa: E402
    GMAIL_FULL_SCOPE,
    EmailSourceError,
    GmailSource,
    authorize_gmail,
    is_privileged_mail_scope,
    token_scope_status,
)

READONLY = GMAIL_READONLY_SCOPE
SEND = "https://www.googleapis.com/auth/gmail.send"
MODIFY = "https://www.googleapis.com/auth/gmail.modify"
METADATA = "https://www.googleapis.com/auth/gmail.metadata"


def _fake_service(email="me@example.com"):
    """A Gmail client good enough for ``users().getProfile().execute()``."""
    return mock.Mock(
        **{
            "users.return_value.getProfile.return_value.execute.return_value": {
                "emailAddress": email
            }
        }
    )


class PrivilegedScopeTests(unittest.TestCase):
    def test_readonly_is_never_privileged(self):
        self.assertFalse(is_privileged_mail_scope(READONLY))

    def test_full_mailbox_is_privileged(self):
        self.assertTrue(is_privileged_mail_scope(GMAIL_FULL_SCOPE))

    def test_send_modify_metadata_are_privileged(self):
        for scope in (SEND, MODIFY, METADATA, "https://www.googleapis.com/auth/gmail.labels"):
            self.assertTrue(is_privileged_mail_scope(scope), scope)

    def test_unrelated_identity_scope_is_not_privileged(self):
        # ``openid``/userinfo are added by some Google flows and grant no mail
        # power, so they must not raise a false alarm.
        self.assertFalse(
            is_privileged_mail_scope("https://www.googleapis.com/auth/userinfo.email")
        )
        self.assertFalse(is_privileged_mail_scope("openid"))

    def test_non_string_is_not_privileged(self):
        self.assertFalse(is_privileged_mail_scope(None))
        self.assertFalse(is_privileged_mail_scope(123))


class TokenScopeStatusTests(unittest.TestCase):
    def test_readonly_only_is_clean(self):
        status = token_scope_status({"scopes": [READONLY]})
        self.assertTrue(status["known"])
        self.assertEqual(status["missing"], [])
        self.assertEqual(status["excess"], [])

    def test_excess_is_reported_but_readonly_is_not_missing(self):
        status = token_scope_status({"scopes": [READONLY, SEND]})
        self.assertEqual(status["missing"], [])
        self.assertEqual(status["excess"], [SEND])

    def test_missing_readonly_is_reported(self):
        status = token_scope_status({"scopes": [METADATA]})
        self.assertIn(READONLY, status["missing"])

    def test_scopes_may_be_a_space_separated_string(self):
        status = token_scope_status({"scopes": f"{READONLY}  {SEND}"})
        self.assertTrue(status["known"])
        self.assertEqual(status["excess"], [SEND])

    def test_absent_scopes_are_not_guessed(self):
        for data in (None, {}, {"scopes": None}, {"scopes": []}, "not a dict"):
            status = token_scope_status(data)
            self.assertFalse(status["known"], data)
            self.assertEqual(status["missing"], [])
            self.assertEqual(status["excess"], [])

    def test_required_can_be_overridden(self):
        status = token_scope_status({"scopes": [READONLY]}, required=[])
        self.assertEqual(status["missing"], [])


class SourceScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _config(self, token=None):
        cfg = Config(
            database_path=self.root / "x.db",
            gmail_credentials_file=self.root / "credentials.json",
            gmail_token_file=self.root / "token.json",
        )
        if token is not None:
            cfg.gmail_token_file.write_text(json.dumps(token), encoding="utf-8")
        return cfg

    def test_scope_status_reads_the_token_file(self):
        source = GmailSource(self._config({"scopes": [READONLY, SEND]}))
        self.assertEqual(source.scope_status()["excess"], [SEND])

    def test_missing_token_file_reports_unknown(self):
        source = GmailSource(self._config())
        self.assertFalse(source.scope_status()["known"])

    def test_corrupt_token_file_reports_unknown_not_a_crash(self):
        cfg = self._config()
        cfg.gmail_token_file.write_text("{not json", encoding="utf-8")
        self.assertFalse(GmailSource(cfg).scope_status()["known"])

    def test_authorize_and_describe_reports_account_scopes_and_status(self):
        cfg = self._config({"refresh_token": "r", "scopes": [READONLY, SEND]})
        with mock.patch.object(
            GmailSource, "_authenticate", return_value=_fake_service("a@b.com")
        ):
            report = GmailSource(cfg).authorize_and_describe()
        self.assertEqual(report["account"], "a@b.com")
        self.assertTrue(report["scopes_known"])
        self.assertEqual(report["scope_status"]["excess"], [SEND])
        self.assertTrue(report["token_file"].endswith("token.json"))

    def test_profile_read_failure_does_not_break_consent(self):
        cfg = self._config({"refresh_token": "r", "scopes": [READONLY]})
        broken = mock.Mock()
        broken.users.return_value.getProfile.side_effect = RuntimeError("boom")
        with mock.patch.object(GmailSource, "_authenticate", return_value=broken):
            report = GmailSource(cfg).authorize_and_describe()
        self.assertIsNone(report["account"])
        self.assertEqual(report["scope_status"]["excess"], [])


class AuthorizeCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.out = []

    def _config(self, scopes=None, with_token=True):
        cfg = Config(
            database_path=self.root / "x.db",
            gmail_credentials_file=self.root / "credentials.json",
            gmail_token_file=self.root / "token.json",
        )
        cfg.gmail_credentials_file.write_text("{}", encoding="utf-8")
        if with_token:
            token = {"refresh_token": "r"}
            if scopes is not None:
                token["scopes"] = scopes
            cfg.gmail_token_file.write_text(json.dumps(token), encoding="utf-8")
        return cfg

    def _run(self, source_patch, cfg):
        with mock.patch.object(GmailSource, "_authenticate", source_patch):
            return authorize_gmail(cfg, out=self.out.append)

    def test_readonly_consent_succeeds(self):
        cfg = self._config([READONLY])
        code = self._run(lambda self: _fake_service("me@x.com"), cfg)
        self.assertEqual(code, 0)
        joined = "\n".join(self.out)
        self.assertIn("me@x.com", joined)
        self.assertIn("Read-only confirmed", joined)

    def test_over_scoped_token_is_refused(self):
        cfg = self._config([READONLY, GMAIL_FULL_SCOPE])
        code = self._run(lambda self: _fake_service(), cfg)
        self.assertEqual(code, 1)
        joined = "\n".join(self.out)
        self.assertIn("Least-privilege violation", joined)
        self.assertIn(GMAIL_FULL_SCOPE, joined)
        self.assertIn("--authorize", joined)

    def test_token_missing_readonly_scope_is_refused(self):
        cfg = self._config([METADATA])
        code = self._run(lambda self: _fake_service(), cfg)
        self.assertEqual(code, 1)
        self.assertIn("does not grant gmail.readonly", "\n".join(self.out))

    def test_token_without_recorded_scopes_succeeds_with_a_caveat(self):
        cfg = self._config(scopes=None)
        code = self._run(lambda self: _fake_service(), cfg)
        self.assertEqual(code, 0)
        self.assertIn("least privilege", "\n".join(self.out))

    def test_non_retryable_auth_error_exits_one(self):
        cfg = self._config([READONLY])

        def boom(self):
            raise EmailSourceError("OAuth client file not found", retryable=False)

        code = self._run(boom, cfg)
        self.assertEqual(code, 1)
        joined = "\n".join(self.out)
        self.assertIn("[FAIL]", joined)
        self.assertIn("README section 5", joined)

    def test_retryable_auth_error_mentions_retry(self):
        cfg = self._config([READONLY])

        def boom(self):
            raise EmailSourceError("no network", retryable=True)

        code = self._run(boom, cfg)
        self.assertEqual(code, 1)
        self.assertIn("transient", "\n".join(self.out))

    def test_unexpected_error_is_contained(self):
        cfg = self._config([READONLY])

        def boom(self):
            raise RuntimeError("weird google bug")

        code = self._run(boom, cfg)
        self.assertEqual(code, 1)
        self.assertIn("Unexpected authorization error", "\n".join(self.out))


class SchedulerAuthorizeRoutingTests(unittest.TestCase):
    """``python scheduler.py --authorize`` must never start monitoring."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "credentials.json").write_text("{}", encoding="utf-8")
        (self.root / "token.json").write_text(
            json.dumps(
                {"refresh_token": "r", "scopes": [GMAIL_READONLY_SCOPE]}
            ),
            encoding="utf-8",
        )

    def _env(self):
        return {
            "USE_MOCK_SOURCE": "true",  # must be overridden by --authorize
            "DATABASE_PATH": str(self.root / "sched.db"),
            "GMAIL_CREDENTIALS_FILE": str(self.root / "credentials.json"),
            "GMAIL_TOKEN_FILE": str(self.root / "token.json"),
            "ENABLE_DESKTOP_NOTIFICATIONS": "false",
        }

    def test_authorize_runs_consent_and_never_monitors(self):
        with mock.patch.dict(os.environ, self._env()):
            with mock.patch.object(
                GmailSource, "_authenticate", return_value=_fake_service("s@x.com")
            ) as auth:
                out = io.StringIO()
                with mock.patch("sys.stdout", out):
                    code = scheduler.main(["--authorize"])
        self.assertEqual(code, 0)
        self.assertTrue(auth.called)
        output = out.getvalue()
        self.assertIn("s@x.com", output)
        self.assertIn("Read-only confirmed", output)


if __name__ == "__main__":
    unittest.main()
