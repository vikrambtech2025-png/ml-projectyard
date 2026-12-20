"""The preflight ``doctor`` report.

These tests pin the two properties that make the doctor trustworthy before a
live run: it must never claim readiness it cannot verify, and it must never
print a secret while checking credentials.
"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import doctor  # noqa: E402
from config import Config, ConfigError  # noqa: E402

VALID_INSTALLED = {
    "installed": {
        "client_id": "123.apps.googleusercontent.com",
        "project_id": "demo",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_secret": "CLIENT-SECRET-VALUE",
        "redirect_uris": ["http://localhost"],
    }
}


class DoctorTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def _config(self, **overrides) -> Config:
        values = dict(
            database_path=self.root / "doctor.db",
            gmail_credentials_file=self.root / "credentials.json",
            gmail_token_file=self.root / "token.json",
            use_mock_source=True,
        )
        values.update(overrides)
        return Config(**values)

    @staticmethod
    def _find(checks, name):
        return next(c for c in checks if c.name == name)

    def _write_json(self, path: Path, obj) -> None:
        path.write_text(json.dumps(obj), encoding="utf-8")


class DoctorStructureTests(DoctorTestBase):
    def test_runs_offline_and_reports_every_check(self):
        checks = doctor.run_checks(self._config())
        names = [c.name for c in checks]
        for expected in (
            "python",
            "config",
            "dependencies",
            "credentials",
            "oauth token",
            "database",
            "notifications",
            "encryption",
        ):
            self.assertIn(expected, names)
        self.assertTrue(
            all(c.status in {"ok", "info", "warn", "fail"} for c in checks)
        )

    def test_invalid_env_becomes_a_config_failure_not_a_crash(self):
        with mock.patch.object(
            doctor.Config,
            "from_env",
            side_effect=ConfigError("POLL_INTERVAL_SECONDS must be >= 15"),
        ):
            checks = doctor.run_checks()
        config = self._find(checks, "config")
        self.assertEqual(config.status, "fail")
        self.assertIn("must be", config.detail)
        self.assertTrue(config.fix)


class CredentialCheckTests(DoctorTestBase):
    def test_mock_mode_does_not_require_credentials(self):
        checks = doctor.run_checks(self._config(use_mock_source=True))
        self.assertNotEqual(self._find(checks, "credentials").status, "fail")

    def test_live_mode_without_credentials_fails_with_a_fix(self):
        checks = doctor.run_checks(self._config(use_mock_source=False))
        cred = self._find(checks, "credentials")
        self.assertEqual(cred.status, "fail")
        self.assertIn("credentials.json", cred.detail)
        self.assertTrue(cred.fix)

    def test_valid_installed_credentials_pass(self):
        self._write_json(self.root / "credentials.json", VALID_INSTALLED)
        checks = doctor.run_checks(self._config(use_mock_source=False))
        self.assertEqual(self._find(checks, "credentials").status, "ok")

    def test_malformed_credentials_json_fails(self):
        (self.root / "credentials.json").write_text("{ not json", encoding="utf-8")
        checks = doctor.run_checks(self._config(use_mock_source=False))
        cred = self._find(checks, "credentials")
        self.assertEqual(cred.status, "fail")
        self.assertIn("not valid JSON", cred.detail)

    def test_web_client_is_only_a_warning(self):
        self._write_json(
            self.root / "credentials.json", {"web": VALID_INSTALLED["installed"]}
        )
        checks = doctor.run_checks(self._config(use_mock_source=False))
        self.assertEqual(self._find(checks, "credentials").status, "warn")


class TokenCheckTests(DoctorTestBase):
    def test_missing_token_is_informational(self):
        checks = doctor.run_checks(self._config(use_mock_source=False))
        self.assertEqual(self._find(checks, "oauth token").status, "info")

    def test_token_with_refresh_token_is_ok(self):
        self._write_json(
            self.root / "token.json",
            {
                "token": "ya29.abc",
                "refresh_token": "1//refresh",
                "client_id": "x",
                "scopes": ["https://www.googleapis.com/auth/gmail.readonly"],
            },
        )
        checks = doctor.run_checks(self._config(use_mock_source=False))
        self.assertEqual(self._find(checks, "oauth token").status, "ok")

    def test_token_without_refresh_token_warns(self):
        self._write_json(self.root / "token.json", {"token": "ya29.abc"})
        checks = doctor.run_checks(self._config(use_mock_source=False))
        self.assertEqual(self._find(checks, "oauth token").status, "warn")

    def test_token_without_recorded_scopes_is_informational(self):
        self._write_json(
            self.root / "token.json",
            {"token": "ya29.abc", "refresh_token": "1//refresh"},
        )
        checks = doctor.run_checks(self._config(use_mock_source=False))
        check = self._find(checks, "oauth token")
        self.assertEqual(check.status, "info")
        self.assertIn("least privilege", check.detail)


class TokenScopeCheckTests(DoctorTestBase):
    """A cached token must never grant more than read-only (least privilege)."""

    def _token(self, scopes):
        self._write_json(
            self.root / "token.json",
            {"token": "ya29.abc", "refresh_token": "1//r", "scopes": scopes},
        )
        return self._find(
            doctor.run_checks(self._config(use_mock_source=False)), "oauth token"
        )

    def test_readonly_scope_passes(self):
        check = self._token(["https://www.googleapis.com/auth/gmail.readonly"])
        self.assertEqual(check.status, "ok")
        self.assertIn("read-only", check.detail)

    def test_full_mailbox_scope_warns_with_a_fix(self):
        check = self._token(
            [
                "https://www.googleapis.com/auth/gmail.readonly",
                "https://mail.google.com/",
            ]
        )
        self.assertEqual(check.status, "warn")
        self.assertIn("more than read-only", check.detail)
        self.assertIn("--authorize", check.fix)

    def test_send_scope_warns(self):
        check = self._token(["https://www.googleapis.com/auth/gmail.send"])
        self.assertEqual(check.status, "warn")
        self.assertIn("gmail.send", check.detail)

    def test_missing_readonly_scope_warns(self):
        check = self._token(["https://www.googleapis.com/auth/gmail.metadata"])
        self.assertEqual(check.status, "warn")
        self.assertIn("does not grant", check.detail)

    def test_scope_check_never_leaks_scope_into_secret_report(self):
        # Regression guard: only scope *names* appear, never token material.
        self._write_json(
            self.root / "token.json",
            {
                "token": "ya29.SECRET-ACCESS",
                "refresh_token": "REFRESH-SECRET-VALUE",
                "scopes": ["https://mail.google.com/"],
            },
        )
        report = doctor.format_report(
            doctor.run_checks(self._config(use_mock_source=False))
        )
        self.assertNotIn("SECRET-ACCESS", report)
        self.assertNotIn("REFRESH-SECRET-VALUE", report)


class SecretSafetyTests(DoctorTestBase):
    def test_report_never_contains_secret_values(self):
        self._write_json(self.root / "credentials.json", VALID_INSTALLED)
        self._write_json(
            self.root / "token.json",
            {"token": "ya29.SECRET-ACCESS", "refresh_token": "REFRESH-SECRET-VALUE"},
        )
        report = doctor.format_report(
            doctor.run_checks(self._config(use_mock_source=False))
        )
        for secret in (
            "CLIENT-SECRET-VALUE",
            "ya29.SECRET-ACCESS",
            "REFRESH-SECRET-VALUE",
        ):
            self.assertNotIn(secret, report)


class MainCliTests(DoctorTestBase):
    def _env(self):
        return {
            "USE_MOCK_SOURCE": "true",
            "DATABASE_PATH": str(self.root / "cli.db"),
            "GMAIL_CREDENTIALS_FILE": str(self.root / "credentials.json"),
            "GMAIL_TOKEN_FILE": str(self.root / "token.json"),
            "ENABLE_DESKTOP_NOTIFICATIONS": "false",
        }

    def test_mock_run_exits_zero_and_prints_a_report(self):
        with mock.patch.dict(os.environ, self._env()):
            out = io.StringIO()
            with redirect_stdout(out):
                code = doctor.main([])
        self.assertEqual(code, 0)
        self.assertIn("Email Agent doctor", out.getvalue())

    def test_json_output_is_machine_readable(self):
        with mock.patch.dict(os.environ, self._env()):
            out = io.StringIO()
            with redirect_stdout(out):
                code = doctor.main(["--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out.getvalue())
        self.assertTrue(any(item["name"] == "database" for item in payload))


if __name__ == "__main__":
    unittest.main()
