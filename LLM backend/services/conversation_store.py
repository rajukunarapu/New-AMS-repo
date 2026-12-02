"""Account-scoped read results shared across backend workers on the same host."""
import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from pydantic import BaseModel, Field


class ReadResult(BaseModel):
    kind: str = "tickets"
    ticket_ids: list[str] = Field(default_factory=list)
    examined_count: int = 0
    named_sets: dict[str, list[str]] = Field(default_factory=dict)
    filters: dict = Field(default_factory=dict)
    missing: list[str] = Field(default_factory=list)
    topic: str = ""
    client: str | None = None
    status: str | None = None
    structured: bool = True
    ambiguous: bool = False
    created_at: float = Field(default_factory=time.time)


class ConversationStore:
    def __init__(self, path=None):
        self.path = Path(path or os.getenv("AMS_CONVERSATION_DB_PATH") or
                         Path(__file__).resolve().parents[1] / "data" / "conversations.db")

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        try:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS read_results "
                "(identity TEXT PRIMARY KEY, payload TEXT NOT NULL, expires REAL NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS drafts "
                "(identity TEXT PRIMARY KEY, payload TEXT NOT NULL, expires REAL NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS conversation_leases "
                "(identity TEXT PRIMARY KEY, owner TEXT NOT NULL, expires REAL NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS completed_submissions "
                "(fingerprint TEXT PRIMARY KEY, payload TEXT NOT NULL, expires REAL NOT NULL)"
            )
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _identity(email, session):
        return hashlib.sha256(json.dumps([email.strip().casefold(), session or ""]).encode()).hexdigest()

    def save(self, email, session, result):
        identity = self._identity(email, session)
        with self._connect() as connection:
            connection.execute("DELETE FROM read_results WHERE expires < ?", (time.time(),))
            connection.execute(
                "INSERT INTO read_results VALUES (?, ?, ?) "
                "ON CONFLICT(identity) DO UPDATE SET payload=excluded.payload, expires=excluded.expires",
                (identity, result.model_dump_json(), time.time() + 1800),
            )

    def load(self, email, session):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM read_results WHERE identity=? AND expires>?",
                (self._identity(email, session), time.time()),
            ).fetchone()
        return ReadResult.model_validate_json(row[0]) if row else None

    def save_draft(self, identity, draft):
        key = hashlib.sha256(identity.encode()).hexdigest()
        with self._connect() as connection:
            connection.execute("DELETE FROM drafts WHERE expires < ?", (time.time(),))
            connection.execute(
                "INSERT INTO drafts VALUES (?, ?, ?) "
                "ON CONFLICT(identity) DO UPDATE SET payload=excluded.payload, expires=excluded.expires",
                (key, json.dumps(draft), time.time() + 1800),
            )

    def load_draft(self, identity):
        key = hashlib.sha256(identity.encode()).hexdigest()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM drafts WHERE identity=? AND expires>?", (key, time.time()),
            ).fetchone()
            if row:
                connection.execute("UPDATE drafts SET expires=? WHERE identity=?", (time.time() + 1800, key))
        return json.loads(row[0]) if row else None

    def clear_draft(self, identity):
        key = hashlib.sha256(identity.encode()).hexdigest()
        with self._connect() as connection:
            connection.execute("DELETE FROM drafts WHERE identity=?", (key,))

    def claim(self, identity, owner):
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM conversation_leases WHERE expires < ?", (time.time(),))
            cursor = connection.execute(
                "INSERT OR IGNORE INTO conversation_leases VALUES (?, ?, ?)",
                (identity, owner, time.time() + 180),
            )
            return cursor.rowcount == 1

    def release(self, identity, owner):
        with self._connect() as connection:
            connection.execute("DELETE FROM conversation_leases WHERE identity=? AND owner=?", (identity, owner))

    def completed_submission(self, fingerprint):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM completed_submissions WHERE fingerprint=? AND expires>?",
                (fingerprint, time.time()),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def save_submission(self, fingerprint, payload):
        with self._connect() as connection:
            connection.execute("DELETE FROM completed_submissions WHERE expires < ?", (time.time(),))
            connection.execute(
                "INSERT OR REPLACE INTO completed_submissions VALUES (?, ?, ?)",
                (fingerprint, json.dumps(payload), time.time() + 1800),
            )
