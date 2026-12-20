"""Encryption-at-rest: cipher primitives, transparent database encryption,
migration of pre-existing rows, and the end-to-end scheduler path.

Skipped automatically when the optional ``cryptography`` package is absent, so
the core suite still runs with zero extra dependencies.
"""

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import Config, ConfigError  # noqa: E402
from database import Database, EmailRecord  # noqa: E402
from email_client import MockEmailSource  # noqa: E402
from notification_service import ConsoleChannel, NotificationService  # noqa: E402
from scheduler import MonitorService  # noqa: E402
from secure_store import (  # noqa: E402
    PREFIX,
    EncryptionError,
    FieldCipher,
    build_cipher,
    generate_key,
    load_or_create_key,
)

# ``secure_store`` imports safely without cryptography; only the primitives
# below need it, so those tests skip when the optional package is absent.
HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None
requires_crypto = unittest.skipUnless(
    HAS_CRYPTO, "cryptography is not installed"
)


def raw_database_bytes(db_path: str) -> bytes:
    """Concatenate the SQLite file and any WAL/journal sidecars."""
    path = Path(db_path)
    blob = b""
    for candidate in path.parent.glob(path.name + "*"):
        try:
            blob += candidate.read_bytes()
        except OSError:  # pragma: no cover - race with cleanup
            pass
    return blob


@requires_crypto
class FieldCipherTests(unittest.TestCase):
    def setUp(self):
        self.cipher = FieldCipher(generate_key())

    def test_round_trip(self):
        secret = "Pay your invoice by 2026-11-01, ref 8842"
        token = self.cipher.encrypt(secret)
        self.assertTrue(token.startswith(PREFIX))
        self.assertNotIn("invoice", token)
        self.assertEqual(self.cipher.decrypt(token), secret)

    def test_empty_and_none_pass_through(self):
        self.assertEqual(self.cipher.encrypt(""), "")
        self.assertIsNone(self.cipher.encrypt(None))
        self.assertEqual(self.cipher.decrypt(""), "")
        self.assertIsNone(self.cipher.decrypt(None))

    def test_encrypt_is_idempotent_and_decrypt_ignores_plaintext(self):
        token = self.cipher.encrypt("hello")
        self.assertEqual(self.cipher.encrypt(token), token)
        self.assertEqual(self.cipher.decrypt("just plain text"), "just plain text")

    def test_unicode_survives_round_trip(self):
        text = "⚠ Verify your account — कृपया पुष्टि करें"
        self.assertEqual(self.cipher.decrypt(self.cipher.encrypt(text)), text)

    def test_invalid_key_is_rejected(self):
        with self.assertRaises(EncryptionError):
            FieldCipher("not-a-valid-fernet-key")

    def test_wrong_key_cannot_decrypt(self):
        token = FieldCipher(generate_key()).encrypt("top secret")
        with self.assertRaises(EncryptionError):
            FieldCipher(generate_key()).decrypt(token)

    def test_load_or_create_key_reuses_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_path = Path(tmp) / "nested" / "encryption.key"
            first = load_or_create_key(key_path)
            self.assertTrue(key_path.exists())
            self.assertEqual(load_or_create_key(key_path), first)
            # The generated key must be usable.
            self.assertEqual(FieldCipher(first).decrypt(FieldCipher(first).encrypt("x")), "x")


@requires_crypto
class CipherFactoryTests(unittest.TestCase):
    def test_disabled_returns_none(self):
        self.assertIsNone(build_cipher(encrypt_at_rest=False))

    def test_explicit_key_is_used(self):
        key = generate_key()
        cipher = build_cipher(encrypt_at_rest=True, key=key)
        self.assertIsNotNone(cipher)
        self.assertEqual(cipher.decrypt(cipher.encrypt("x")), "x")

    def test_key_file_is_created_when_needed(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_file = Path(tmp) / "encryption.key"
            cipher = build_cipher(encrypt_at_rest=True, key_file=key_file)
            self.assertTrue(key_file.exists())
            self.assertEqual(cipher.decrypt(cipher.encrypt("y")), "y")


@requires_crypto
class EncryptedDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "enc.db")
        self.cipher = FieldCipher(generate_key())
        self.db = Database(self.db_path, cipher=self.cipher)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def _record(self) -> EmailRecord:
        return EmailRecord(
            message_id="m-1",
            content_hash="hash-1",
            sender="Recruiter <hr@example.com>",
            sender_email="hr@example.com",
            subject="Interview invitation",
            snippet="We would like to schedule an interview",
            body="Please confirm your availability for tomorrow at 10:00.",
            category="Important",
            priority="important",
            summary="Interview invitation for tomorrow at 10:00.",
            action_items=["confirm availability"],
            deadlines=["tomorrow"],
            phishing_flags=[],
        )

    def test_round_trip_is_transparent(self):
        self.db.save_email(self._record())
        got = self.db.get_email("m-1")
        self.assertEqual(got.subject, "Interview invitation")
        self.assertEqual(got.body, "Please confirm your availability for tomorrow at 10:00.")
        self.assertEqual(got.action_items, ["confirm availability"])
        self.assertEqual(got.deadlines, ["tomorrow"])

    def test_sensitive_columns_are_not_plaintext_on_disk(self):
        self.db.save_email(self._record())
        self.db.close()
        blob = raw_database_bytes(self.db_path)
        for needle in (
            b"Interview invitation",
            b"confirm your availability",
            b"hr@example.com",
            b"Recruiter",
            b"confirm availability",
        ):
            self.assertNotIn(needle, blob, msg=f"plaintext leak: {needle!r}")
        # Index/dedup columns stay readable so resumption keeps working.
        self.assertIn(b"hash-1", blob)
        self.db = Database(self.db_path, cipher=self.cipher)

    def test_dedup_still_works_when_encrypted(self):
        self.db.save_email(self._record())
        self.assertTrue(self.db.is_processed("m-1"))
        self.assertTrue(self.db.is_duplicate_content("hash-1"))

    def test_search_runs_over_decrypted_content(self):
        self.db.save_email(self._record())
        self.db.save_email(
            EmailRecord(message_id="m-2", subject="Sale", summary="Big discount",
                        category="Promotional", priority="normal")
        )
        self.assertEqual(len(self.db.get_emails(search="interview")), 1)
        self.assertEqual(len(self.db.get_emails(search="discount")), 1)
        self.assertEqual(len(self.db.get_emails(search="nothing-matches")), 0)
        self.assertEqual(self.db.get_emails(search="interview")[0].message_id, "m-1")

    def test_filters_by_cleartext_columns_still_work(self):
        self.db.save_email(self._record())
        self.db.save_email(EmailRecord(message_id="m-3", category="Normal", priority="normal"))
        self.assertEqual(len(self.db.get_emails(category="Important")), 1)
        self.assertEqual(len(self.db.get_emails(priority="normal")), 1)

    def test_notifications_are_encrypted_at_rest(self):
        self.db.add_notification(
            channel="console", title="[URGENT] Interview invitation",
            body="From: hr@example.com\nSummary: schedule an interview",
            message_id="m-1", priority="urgent", dedup_key="email:m-1:console",
        )
        self.db.close()
        blob = raw_database_bytes(self.db_path)
        self.assertNotIn(b"Interview invitation", blob)
        self.assertNotIn(b"hr@example.com", blob)

        self.db = Database(self.db_path, cipher=self.cipher)
        notifs = self.db.get_notifications()
        self.assertEqual(len(notifs), 1)
        self.assertIn("Interview invitation", notifs[0]["title"])
        self.assertIn("hr@example.com", notifs[0]["body"])

    def test_encryption_disabled_reports_false(self):
        plain = Database(":memory:")
        self.assertFalse(plain.encryption_enabled)
        self.assertTrue(self.db.encryption_enabled)
        plain.close()

    def test_migration_encrypts_existing_plaintext_rows(self):
        plain_path = str(Path(self.tmp.name) / "plain.db")
        plain = Database(plain_path)
        # Several rows with long, distinctive text: an in-place UPDATE alone
        # would leave the previous bytes in free pages, so this also guards the
        # post-migration VACUUM.
        for i in range(8):
            rec = self._record()
            rec.message_id = f"m-{i}"
            rec.content_hash = f"hash-{i}"
            rec.subject = f"Unique plaintext subject number {i} " + "x" * 120
            rec.body = f"Unique plaintext body number {i} " + "y" * 300
            rec.summary = f"Unique plaintext summary number {i} " + "z" * 120
            plain.save_email(rec)
        plain.add_notification(channel="console", title="Plain subject", dedup_key="k")
        plain.close()

        before = raw_database_bytes(plain_path)
        self.assertIn(b"Unique plaintext subject number 3", before)

        encrypted = Database(plain_path, cipher=self.cipher)
        result = encrypted.migrate_encryption()
        self.assertEqual(result["emails"], 8)
        self.assertEqual(result["notifications"], 1)
        # Data is still readable through the API...
        self.assertIn("Unique plaintext subject number 3", encrypted.get_email("m-3").subject)

        # ...but no longer recoverable from disk, and a second pass is a no-op.
        encrypted.close()
        blob = raw_database_bytes(plain_path)
        for i in range(8):
            self.assertNotIn(f"Unique plaintext subject number {i}".encode(), blob)
            self.assertNotIn(f"Unique plaintext body number {i}".encode(), blob)
        self.assertNotIn(b"Plain subject", blob)
        self.assertNotIn(b"Interview invitation", blob)

        again = Database(plain_path, cipher=self.cipher)
        self.assertEqual(again.migrate_encryption(), {"emails": 8, "notifications": 1})
        self.assertIn("Unique plaintext subject number 3", again.get_email("m-3").subject)
        again.close()

    def test_migration_requires_a_cipher(self):
        plain = Database(":memory:")
        try:
            with self.assertRaises(RuntimeError):
                plain.migrate_encryption()
        finally:
            plain.close()


@requires_crypto
class EncryptedSchedulerTests(unittest.TestCase):
    """End-to-end: the monitoring loop must work with encryption enabled."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "loop.db")
        self.cfg_kwargs = dict(
            database_path=Path(self.db_path),
            enable_desktop_notifications=False,
            quiet_hours_start="00:00",
            quiet_hours_end="00:00",
            encrypt_at_rest=True,
            encryption_key=generate_key(),
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _service(self) -> MonitorService:
        cfg = Config(**self.cfg_kwargs)
        db = Database(self.db_path, cipher=cfg.build_cipher())
        notifier = NotificationService(cfg, db, channels=[ConsoleChannel()])
        return MonitorService(cfg, source=MockEmailSource(), notifier=notifier, db=db)

    def test_monitoring_resumes_and_dedups_with_encryption(self):
        service = self._service()
        first = service.run_once()
        self.assertEqual(first["new"], 6)
        self.assertEqual(first["errors"], 0)
        titles = [n["title"] for n in service.db.get_notifications()]
        self.assertTrue(titles)
        service.close()

        # Restart against the same encrypted database: nothing reprocessed.
        service2 = self._service()
        second = service2.run_once()
        self.assertEqual(second["new"], 0)
        self.assertEqual(second["skipped"], 6)
        self.assertTrue(service2.db.get_emails())
        service2.close()

        # And the stored mail really is ciphertext on disk.
        blob = raw_database_bytes(self.db_path)
        for needle in (b"Placement Cell", b"URGENT: Final registration",
                       b"college.edu", b"Weekly tech roundup"):
            self.assertNotIn(needle, blob, msg=f"plaintext leak: {needle!r}")


class EncryptedConfigTests(unittest.TestCase):
    ENV_KEYS = (
        "ENCRYPT_AT_REST",
        "EMAIL_AGENT_ENCRYPTION_KEY",
        "EMAIL_AGENT_KEY_FILE",
    )

    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in self.ENV_KEYS}
        for k in self.ENV_KEYS:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_disabled_by_default(self):
        cfg = Config.from_env()
        self.assertFalse(cfg.encrypt_at_rest)
        self.assertIsNone(cfg.build_cipher())

    @requires_crypto
    def test_enabled_with_explicit_key(self):
        os.environ["ENCRYPT_AT_REST"] = "true"
        os.environ["EMAIL_AGENT_ENCRYPTION_KEY"] = generate_key()
        cfg = Config.from_env()
        self.assertTrue(cfg.encrypt_at_rest)
        cipher = cfg.build_cipher()
        self.assertEqual(cipher.decrypt(cipher.encrypt("z")), "z")

    @requires_crypto
    def test_enabled_with_generated_key_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ENCRYPT_AT_REST"] = "true"
            os.environ["EMAIL_AGENT_KEY_FILE"] = str(Path(tmp) / "k.key")
            cfg = Config.from_env()
            cfg.ensure_dirs()
            cipher = cfg.build_cipher()
            self.assertTrue((Path(tmp) / "k.key").exists())
            self.assertEqual(cipher.decrypt(cipher.encrypt("z")), "z")

    @requires_crypto
    def test_invalid_key_fails_validation(self):
        os.environ["ENCRYPT_AT_REST"] = "true"
        os.environ["EMAIL_AGENT_ENCRYPTION_KEY"] = "definitely-not-a-key"
        with self.assertRaises(ConfigError):
            Config.from_env()


if __name__ == "__main__":
    unittest.main()
