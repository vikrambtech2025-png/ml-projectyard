"""SQLite persistence: processed-email state, notifications, and key/value state.

The database is the single source of truth for:
  * which messages have already been processed (deduplication + resumability),
  * the notification history (so we never alert twice for the same email),
  * runtime state such as the last successful synchronization time,
  * dashboard-editable settings.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from email.utils import parseaddr
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

# Columns that hold email content and are encrypted when a cipher is set.
# Identity/index columns (message_id, content_hash, category, priority, dates)
# deliberately stay in cleartext so dedup, filtering, and resumption work.
from secure_store import SENSITIVE_EMAIL_FIELDS, SENSITIVE_NOTIFICATION_FIELDS

SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_emails (
    message_id     TEXT PRIMARY KEY,
    thread_id      TEXT,
    content_hash   TEXT,
    sender         TEXT,
    sender_email   TEXT,
    subject        TEXT,
    received_at    TEXT,
    snippet        TEXT,
    body           TEXT,
    category       TEXT,
    priority       TEXT,
    summary        TEXT,
    action_items   TEXT,   -- JSON list
    deadlines      TEXT,   -- JSON list
    phishing_flags TEXT,   -- JSON list
    body_stored    INTEGER DEFAULT 0,
    processed_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_emails_received ON processed_emails(received_at);
CREATE INDEX IF NOT EXISTS idx_emails_priority ON processed_emails(priority);
CREATE INDEX IF NOT EXISTS idx_emails_category ON processed_emails(category);
CREATE INDEX IF NOT EXISTS idx_emails_hash ON processed_emails(content_hash);

CREATE TABLE IF NOT EXISTS notifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id  TEXT,
    channel     TEXT NOT NULL,
    title       TEXT NOT NULL,
    body        TEXT,
    priority    TEXT,
    status      TEXT NOT NULL DEFAULT 'sent',
    dedup_key   TEXT UNIQUE,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notifications_created ON notifications(created_at);

CREATE TABLE IF NOT EXISTS state (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class EmailRecord:
    """A processed email as stored in the database."""

    message_id: str
    thread_id: str = ""
    content_hash: str = ""
    sender: str = ""
    sender_email: str = ""
    subject: str = ""
    received_at: str = ""
    snippet: str = ""
    body: str = ""
    category: str = "Normal"
    priority: str = "normal"
    summary: str = ""
    action_items: List[str] = field(default_factory=list)
    deadlines: List[str] = field(default_factory=list)
    phishing_flags: List[str] = field(default_factory=list)
    body_stored: bool = False
    processed_at: str = ""

    @property
    def sender_name(self) -> str:
        """Display name derived from the full ``sender`` header."""
        name, addr = parseaddr(self.sender or "")
        return name or addr or self.sender_email

    def to_row(self) -> Dict[str, Any]:
        row = asdict(self)
        row["action_items"] = json.dumps(self.action_items)
        row["deadlines"] = json.dumps(self.deadlines)
        row["phishing_flags"] = json.dumps(self.phishing_flags)
        row["body_stored"] = 1 if self.body_stored else 0
        row["processed_at"] = self.processed_at or utcnow_iso()
        return row

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "EmailRecord":
        def _loads(value: Optional[str]) -> List[str]:
            if not value:
                return []
            try:
                data = json.loads(value)
                return list(data) if isinstance(data, list) else []
            except json.JSONDecodeError:
                return []

        return cls(
            message_id=row["message_id"],
            thread_id=row["thread_id"] or "",
            content_hash=row["content_hash"] or "",
            sender=row["sender"] or "",
            sender_email=row["sender_email"] or "",
            subject=row["subject"] or "",
            received_at=row["received_at"] or "",
            snippet=row["snippet"] or "",
            body=row["body"] or "",
            category=row["category"] or "Normal",
            priority=row["priority"] or "normal",
            summary=row["summary"] or "",
            action_items=_loads(row["action_items"]),
            deadlines=_loads(row["deadlines"]),
            phishing_flags=_loads(row["phishing_flags"]),
            body_stored=bool(row["body_stored"]),
            processed_at=row["processed_at"] or "",
        )


class Database:
    """Thread-safe SQLite wrapper (safe for the scheduler + dashboard)."""

    def __init__(self, path: str | Path, *, cipher: Optional[object] = None):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        # Optional ``secure_store.FieldCipher``. Kept as an untyped object so
        # this module never imports the crypto dependency itself.
        self._cipher = cipher
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        if cipher is not None:
            # Overwrite freed content instead of leaving it on disk. Cheap
            # insurance for the at-rest guarantee; VACUUM covers the rest.
            self._conn.execute("PRAGMA secure_delete=ON")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------ #
    # Optional encryption-at-rest helpers
    # ------------------------------------------------------------------ #
    @property
    def encryption_enabled(self) -> bool:
        return self._cipher is not None

    def _transform(
        self, row: Dict[str, Any], fields: Iterable[str], *, decrypt: bool
    ) -> Dict[str, Any]:
        """Encrypt or decrypt the sensitive fields of a row, in place."""
        if self._cipher is None:
            return row
        for name in fields:
            if name in row:
                value = row[name]
                row[name] = (
                    self._cipher.decrypt(value) if decrypt else self._cipher.encrypt(value)
                )
        return row

    def _decode_email_row(self, row: sqlite3.Row) -> EmailRecord:
        return EmailRecord.from_row(
            self._transform(dict(row), SENSITIVE_EMAIL_FIELDS, decrypt=True)
        )

    def migrate_encryption(self) -> Dict[str, int]:
        """Encrypt any pre-existing plaintext rows in place.

        Enabling encryption only affects *new* writes; this rewrites rows that
        were stored before. It is idempotent: already-encrypted values pass
        through untouched.
        """
        if self._cipher is None:
            raise RuntimeError("migrate_encryption() requires an encryption cipher")
        emails = notifications = 0
        with self._lock:
            for row in self._conn.execute("SELECT * FROM processed_emails"):
                data = self._transform(
                    dict(row), SENSITIVE_EMAIL_FIELDS, decrypt=False
                )
                self._conn.execute(
                    """
                    UPDATE processed_emails SET
                        sender = :sender, sender_email = :sender_email,
                        subject = :subject, snippet = :snippet, body = :body,
                        summary = :summary, action_items = :action_items,
                        deadlines = :deadlines, phishing_flags = :phishing_flags
                    WHERE message_id = :message_id
                    """,
                    data,
                )
                emails += 1
            for row in self._conn.execute("SELECT * FROM notifications"):
                data = self._transform(
                    dict(row), SENSITIVE_NOTIFICATION_FIELDS, decrypt=False
                )
                self._conn.execute(
                    "UPDATE notifications SET title = ?, body = ? WHERE id = ?",
                    (data["title"], data["body"], data["id"]),
                )
                notifications += 1
            self._conn.commit()
        # Updating a row in place can leave the previous bytes in free pages,
        # so rebuild the file; otherwise the "encrypted" database could still
        # hold recoverable plaintext.
        self.compact()
        return {"emails": emails, "notifications": notifications}

    def compact(self) -> None:
        """Checkpoint the WAL and rebuild the file, discarding stale pages."""
        with self._lock:
            self._conn.commit()
            try:
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:  # pragma: no cover - non-WAL databases
                pass
            self._conn.execute("VACUUM")
            self._conn.commit()

    # ------------------------------------------------------------------ #
    # Deduplication / processed state
    # ------------------------------------------------------------------ #
    def is_processed(self, message_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "SELECT 1 FROM processed_emails WHERE message_id = ? LIMIT 1",
                (message_id,),
            )
            return cur.fetchone() is not None

    def is_duplicate_content(self, content_hash: str) -> bool:
        if not content_hash:
            return False
        with self._lock:
            cur = self._conn.execute(
                "SELECT 1 FROM processed_emails WHERE content_hash = ? LIMIT 1",
                (content_hash,),
            )
            return cur.fetchone() is not None

    def save_email(self, record: EmailRecord) -> None:
        row = self._transform(record.to_row(), SENSITIVE_EMAIL_FIELDS, decrypt=False)
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO processed_emails (
                    message_id, thread_id, content_hash, sender, sender_email,
                    subject, received_at, snippet, body, category, priority,
                    summary, action_items, deadlines, phishing_flags,
                    body_stored, processed_at
                ) VALUES (
                    :message_id, :thread_id, :content_hash, :sender, :sender_email,
                    :subject, :received_at, :snippet, :body, :category, :priority,
                    :summary, :action_items, :deadlines, :phishing_flags,
                    :body_stored, :processed_at
                )
                """,
                row,
            )
            self._conn.commit()

    def get_email(self, message_id: str) -> Optional[EmailRecord]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM processed_emails WHERE message_id = ?",
                (message_id,),
            )
            row = cur.fetchone()
        return self._decode_email_row(row) if row else None

    def get_emails(
        self,
        *,
        limit: int = 100,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[EmailRecord]:
        clauses, params = [], []
        if category:
            clauses.append("category = ?")
            params.append(category)
        if priority:
            clauses.append("priority = ?")
            params.append(priority)
        # Encrypted fields cannot be matched with SQL LIKE, so when encryption
        # is on we fetch (still filtered by the cleartext columns) and search
        # over the decrypted records in Python. Scale is a personal inbox.
        python_search = bool(search) and self._cipher is not None
        if search and not python_search:
            clauses.append("(subject LIKE ? OR sender LIKE ? OR summary LIKE ?)")
            like = f"%{search}%"
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            f"SELECT * FROM processed_emails {where} "
            "ORDER BY received_at DESC, processed_at DESC"
        )
        if not python_search:
            sql += " LIMIT ?"
            params.append(limit)
        with self._lock:
            cur = self._conn.execute(sql, params)
            rows = cur.fetchall()
        records = [self._decode_email_row(r) for r in rows]
        if python_search:
            needle = search.lower()
            records = [
                r for r in records
                if needle in f"{r.subject} {r.sender} {r.summary}".lower()
            ][:limit]
        return records

    def count_emails(self) -> int:
        with self._lock:
            cur = self._conn.execute("SELECT COUNT(*) AS n FROM processed_emails")
            return int(cur.fetchone()["n"])

    # ------------------------------------------------------------------ #
    # Notifications
    # ------------------------------------------------------------------ #
    def notification_exists(self, dedup_key: str) -> bool:
        if not dedup_key:
            return False
        with self._lock:
            cur = self._conn.execute(
                "SELECT 1 FROM notifications WHERE dedup_key = ? LIMIT 1",
                (dedup_key,),
            )
            return cur.fetchone() is not None

    def notification_exists_for_message(self, message_id: str) -> bool:
        """True if this email already produced at least one sent alert."""
        if not message_id:
            return False
        with self._lock:
            cur = self._conn.execute(
                "SELECT 1 FROM notifications WHERE message_id = ? "
                "AND status = 'sent' LIMIT 1",
                (message_id,),
            )
            return cur.fetchone() is not None

    def add_notification(
        self,
        *,
        channel: str,
        title: str,
        body: str = "",
        message_id: str = "",
        priority: str = "normal",
        status: str = "sent",
        dedup_key: str = "",
    ) -> None:
        payload = self._transform(
            {"title": title, "body": body},
            SENSITIVE_NOTIFICATION_FIELDS,
            decrypt=False,
        )
        with self._lock:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO notifications
                    (message_id, channel, title, body, priority, status,
                     dedup_key, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    channel,
                    payload["title"],
                    payload["body"],
                    priority,
                    status,
                    dedup_key or None,
                    utcnow_iso(),
                ),
            )
            self._conn.commit()

    def get_notifications(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM notifications ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
            rows = cur.fetchall()
        return [
            self._transform(
                dict(r), SENSITIVE_NOTIFICATION_FIELDS, decrypt=True
            )
            for r in rows
        ]

    # ------------------------------------------------------------------ #
    # Key/value state (resumability + health)
    # ------------------------------------------------------------------ #
    def set_state(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO state (key, value) VALUES (?, ?)",
                (key, value),
            )
            self._conn.commit()

    def get_state(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT value FROM state WHERE key = ?", (key,)
            )
            row = cur.fetchone()
        return row["value"] if row else default

    # ------------------------------------------------------------------ #
    # Dashboard settings
    # ------------------------------------------------------------------ #
    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )
            self._conn.commit()

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            )
            row = cur.fetchone()
        return row["value"] if row else default

    def get_all_settings(self) -> Dict[str, str]:
        with self._lock:
            cur = self._conn.execute("SELECT key, value FROM settings")
            return {r["key"]: r["value"] for r in cur.fetchall()}
