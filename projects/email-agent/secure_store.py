"""Optional encryption-at-rest for locally stored email content.

The objective asks to *encrypt sensitive local data where practical*. This
module implements that as an **opt-in, free, offline** feature:

* Sensitive columns (sender, subject, snippet, body, summary, action items,
  deadlines, phishing flags, and notification text) are encrypted with
  AES-128-CBC + HMAC-SHA256 (Fernet, from the well-vetted ``cryptography``
  package) before they are written to SQLite.
* Non-sensitive, index/dedup columns (message id, content hash, category,
  priority, timestamps) stay in cleartext so deduplication, filtering, and
  resumption keep working.
* The key comes from ``EMAIL_AGENT_ENCRYPTION_KEY`` or, if unset, from a
  git-ignored key file (``EMAIL_AGENT_KEY_FILE``). A fresh key is generated on
  first use.

Honest threat model — this is *not* a substitute for full-disk encryption:

* It protects the ``.db`` file at rest: accidental sharing, cloud-synced
  folders, backups, or a copied file leak no readable mail without the key.
* It does **not** protect against an attacker who already controls your user
  account and can read both the database and the key file. Keep using
  BitLocker / device encryption as well.

The module is deliberately import-safe: ``cryptography`` is only needed when
encryption is actually enabled, so the mock prototype and the rest of the test
suite run without it.
"""

from __future__ import annotations

import argparse
import os
import stat
import sys
from pathlib import Path
from typing import Optional

# Marker so we can tell an already-encrypted value from a legacy cleartext one.
# Keeping the version allows a future key/cipher upgrade without ambiguity.
PREFIX = "enc:v1:"

# Columns that must never sit in the SQLite file as readable text.
SENSITIVE_EMAIL_FIELDS = (
    "sender",
    "sender_email",
    "subject",
    "snippet",
    "body",
    "summary",
    "action_items",
    "deadlines",
    "phishing_flags",
)
SENSITIVE_NOTIFICATION_FIELDS = ("title", "body")


class EncryptionError(RuntimeError):
    """Raised when encryption is requested but cannot be set up or used."""


def _require_cryptography():
    try:  # imported lazily so the dependency stays optional
        from cryptography.fernet import Fernet  # noqa: F401
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise EncryptionError(
            "ENCRYPT_AT_REST is enabled but the 'cryptography' package is not "
            "installed. Install it with:  python -m pip install cryptography"
        ) from exc


def generate_key() -> str:
    """Return a new urlsafe-base64 Fernet key."""
    _require_cryptography()
    from cryptography.fernet import Fernet

    return Fernet.generate_key().decode("ascii")


def restrict_permissions(path: Path) -> None:
    """Best-effort owner-only permissions for a secret file (key or token).

    On Windows ``os.chmod`` only toggles the read-only bit, so this is a
    convenience rather than a guarantee; the README explains how to lock the
    file down further with ``icacls``.
    """
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:  # pragma: no cover - platform dependent
        pass


def load_or_create_key(path: Path) -> str:
    """Read the key file, creating it (and its parent) if it does not exist."""
    path = Path(path)
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
        if not key:
            raise EncryptionError(f"Encryption key file is empty: {path}")
        return key
    key = generate_key()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key + "\n", encoding="utf-8")
    restrict_permissions(path)
    return key


def normalize_key(key: str) -> str:
    """Trim whitespace/quotes from a user-supplied key and sanity-check it."""
    cleaned = (key or "").strip().strip('"').strip("'")
    if not cleaned:
        raise EncryptionError("Encryption key is empty.")
    return cleaned


class FieldCipher:
    """Encrypt/decrypt individual text fields with a symmetric key."""

    def __init__(self, key: str):
        _require_cryptography()
        from cryptography.fernet import Fernet

        key = normalize_key(key)
        try:
            self._fernet = Fernet(key.encode("ascii"))
        except Exception as exc:
            raise EncryptionError(
                "Invalid encryption key. Expected an urlsafe-base64 32-byte "
                "Fernet key; generate one with "
                "`python -m secure_store --generate-key`."
            ) from exc

    @staticmethod
    def is_encrypted(value: object) -> bool:
        return isinstance(value, str) and value.startswith(PREFIX)

    def encrypt(self, value: Optional[object]) -> Optional[object]:
        """Encrypt a value. Empty values and already-encrypted text pass through."""
        if value is None or value == "":
            return value
        if self.is_encrypted(value):
            return value
        token = self._fernet.encrypt(str(value).encode("utf-8")).decode("ascii")
        return PREFIX + token

    def decrypt(self, value: Optional[object]) -> Optional[object]:
        """Decrypt a value, passing through anything that is not ciphertext."""
        if not self.is_encrypted(value):
            return value
        token = value[len(PREFIX):]
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except Exception as exc:
            raise EncryptionError(
                "Could not decrypt stored data — the encryption key does not "
                "match this database. Restore the original key or database."
            ) from exc


def build_cipher(
    *, encrypt_at_rest: bool, key: str = "", key_file: Optional[Path] = None
) -> Optional[FieldCipher]:
    """Factory used by ``config.Config.build_cipher``."""
    if not encrypt_at_rest:
        return None
    material = normalize_key(key) if key else load_or_create_key(
        Path(key_file) if key_file else Path("data/encryption.key")
    )
    return FieldCipher(material)


def _main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Encryption-at-rest helpers for the Email Agent."
    )
    parser.add_argument(
        "--generate-key",
        action="store_true",
        help="print a new urlsafe-base64 Fernet key and exit",
    )
    args = parser.parse_args(argv)

    if args.generate_key:
        print(generate_key())
        print(
            "\nAdd it to .env as EMAIL_AGENT_ENCRYPTION_KEY=<key> and set "
            "ENCRYPT_AT_REST=true,\nor leave the key empty to auto-generate "
            "EMAIL_AGENT_KEY_FILE (default data/encryption.key).",
            file=sys.stderr,
        )
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover - manual helper
    raise SystemExit(_main())
