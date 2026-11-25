"""SQLite persistence for submissions (gateway-local state; the backend ledger is the system of record)."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


class SubmissionRepository:
    def __init__(self, db_path: Path):
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS submission (
                       id TEXT PRIMARY KEY,
                       message_id TEXT UNIQUE NOT NULL,
                       correlation_id TEXT,
                       idempotency_key TEXT,
                       created_at TEXT NOT NULL,
                       data TEXT NOT NULL)"""
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS ix_sub_idem ON submission(idempotency_key)")
            self._conn.commit()

    def insert(self, sub: dict[str, Any]) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO submission(id, message_id, correlation_id, idempotency_key, created_at, data) VALUES (?,?,?,?,?,?)",
                (
                    sub["submissionId"],
                    sub["messageId"],
                    sub.get("correlationId"),
                    sub.get("idempotencyKey"),
                    sub["createdAt"],
                    json.dumps(sub),
                ),
            )
            self._conn.commit()

    def update(self, sub: dict[str, Any]) -> None:
        with self._lock:
            self._conn.execute("UPDATE submission SET data=? WHERE id=?", (json.dumps(sub), sub["submissionId"]))
            self._conn.commit()

    def _one(self, sql: str, args: tuple) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(sql, args).fetchone()
        return json.loads(row[0]) if row else None

    def get(self, submission_id: str) -> dict[str, Any] | None:
        return self._one("SELECT data FROM submission WHERE id=?", (submission_id,))

    def by_message_id(self, message_id: str) -> dict[str, Any] | None:
        return self._one("SELECT data FROM submission WHERE message_id=?", (message_id,))

    def by_idempotency_key(self, key: str) -> dict[str, Any] | None:
        """Latest attempt for the key (a NACK/FAILED submission may be followed by further attempts)."""
        return self._one("SELECT data FROM submission WHERE idempotency_key=? ORDER BY created_at DESC, rowid DESC LIMIT 1", (key,))

    def attempts_by_idempotency_key(self, key: str) -> list[dict[str, Any]]:
        """All attempts for the key, oldest first."""
        with self._lock:
            rows = self._conn.execute("SELECT data FROM submission WHERE idempotency_key=? ORDER BY created_at, rowid", (key,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def list(self, limit: int = 100, offset: int = 0, **filters: str | None) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            rows = self._conn.execute("SELECT data FROM submission ORDER BY created_at DESC").fetchall()
        items = [json.loads(r[0]) for r in rows]
        for key, value in filters.items():
            if value:
                items = [i for i in items if str(i.get(key, "")).upper() == value.upper()]
        return items[offset : offset + limit], len(items)

    def clear(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM submission")
            self._conn.commit()
