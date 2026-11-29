"""Local SQLite queue for log records that could not reach Firebase."""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import uuid
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)


class QueueService:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._path = settings.local_queue_db
        self._ready = False

    def initialize(self) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS pending_logs (
                        id TEXT PRIMARY KEY,
                        created_at INTEGER NOT NULL,
                        attempts INTEGER NOT NULL DEFAULT 0,
                        last_error TEXT,
                        payload TEXT NOT NULL
                    )
                    """
                )
            self._ready = True
            logger.info("log queue ready at %s", self._path)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)

    @property
    def ready(self) -> bool:
        return self._ready

    def enqueue(self, log_id: str, payload: dict[str, Any], error: str = "") -> None:
        if not self._ready:
            logger.error("queue not ready; dropping log %s", log_id)
            return
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pending_logs (id, created_at, attempts, last_error, payload)
                VALUES (?, ?, 0, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    last_error = excluded.last_error,
                    payload = excluded.payload
                """,
                (log_id, int(time.time()), error[:500], json.dumps(payload, ensure_ascii=False)),
            )
        logger.warning("log %s queued locally (%s)", log_id, error[:120])

    def pending(self, limit: int = 20) -> list[tuple[str, dict[str, Any], int]]:
        if not self._ready:
            return []
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, payload, attempts FROM pending_logs ORDER BY created_at LIMIT ?",
                (limit,),
            ).fetchall()
        return [(row[0], json.loads(row[1]), int(row[2])) for row in rows]

    def mark_sent(self, log_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM pending_logs WHERE id = ?", (log_id,))

    def mark_failed(self, log_id: str, error: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE pending_logs SET attempts = attempts + 1, last_error = ? WHERE id = ?",
                (error[:500], log_id),
            )

    def stats(self) -> dict[str, Any]:
        if not self._ready:
            return {"ready": False, "pending": 0}
        with self._lock, self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM pending_logs").fetchone()[0]
        return {"ready": True, "pending": int(count), "path": str(self._path)}

    @staticmethod
    def new_id() -> str:
        return f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:8]}"


queue_service = QueueService()
