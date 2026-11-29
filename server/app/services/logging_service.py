"""Command execution logs: RTDB first, local SQLite queue as fallback."""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.config import settings
from app.services.firebase_service import firebase_service
from app.services.queue_service import queue_service

logger = logging.getLogger(__name__)

SECRET_KEYS = ("password", "token", "secret", "apikey", "api_key", "authorization")


def _clip(value: str, limit: int) -> str:
    if value is None:
        return ""
    text = str(value)
    return text if len(text) <= limit else text[:limit] + "\n…(truncated)"


def _scrub(payload: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in payload.items():
        if any(secret in key.lower() for secret in SECRET_KEYS):
            continue
        clean[key] = value
    return clean


class LoggingService:
    def build(
        self,
        command: str,
        sender: str,
        chat_id: str,
        chat_name: str,
        received_at: int | None = None,
        sender_uid: str | None = None,
        message_id: str | None = None,
    ) -> dict[str, Any]:
        return {
            "logId": queue_service.new_id(),
            "command": command,
            "sender": sender,
            "senderUid": sender_uid,   # never invented; null when unknown
            "chatId": chat_id,
            "chatName": chat_name,
            "messageId": message_id,
            "receivedAt": received_at or int(time.time() * 1000),
            "executedAt": None,
            "completedAt": None,
            "status": "received",
            "executionTime": None,
            "stdout": "",
            "stderr": "",
            "error": "",
            "accessGranted": None,
            "deviceId": "airgap-phone-1",
        }

    def finish(
        self,
        record: dict[str, Any],
        *,
        status: str,
        stdout: str = "",
        stderr: str = "",
        error: str = "",
        access_granted: bool | None = None,
        executed_at: int | None = None,
    ) -> dict[str, Any]:
        record = dict(record)
        record["status"] = status
        record["stdout"] = _clip(stdout, settings.command_log_stdout_max_chars)
        record["stderr"] = _clip(stderr, settings.command_log_stderr_max_chars)
        record["error"] = _clip(error, 2000)
        record["accessGranted"] = access_granted
        record["executedAt"] = executed_at or record.get("executedAt") or record["receivedAt"]
        record["completedAt"] = int(time.time() * 1000)
        record["executionTime"] = record["completedAt"] - record["receivedAt"]
        return record

    def save(self, record: dict[str, Any]) -> None:
        log_id = record["logId"]
        payload = _scrub(record)
        try:
            firebase_service.write(
                f"{settings.server_logs_path}/{log_id}", payload
            )
        except Exception as exc:
            logger.warning("RTDB log upload failed for %s: %s", log_id, exc)
            queue_service.enqueue(log_id, payload, str(exc))
        self._append_local(record)

    def flush_queue(self, limit: int = 20) -> dict[str, int]:
        sent = 0
        failed = 0
        for log_id, payload, _attempts in queue_service.pending(limit):
            try:
                firebase_service.write(f"{settings.server_logs_path}/{log_id}", payload)
                queue_service.mark_sent(log_id)
                sent += 1
            except Exception as exc:
                queue_service.mark_failed(log_id, str(exc))
                failed += 1
        return {"sent": sent, "failed": failed}

    def _append_local(self, record: dict[str, Any]) -> None:
        try:
            settings.local_log_dir.mkdir(parents=True, exist_ok=True)
            day = time.strftime("%Y-%m-%d", time.localtime(record["receivedAt"] / 1000))
            path = settings.local_log_dir / f"{day}.jsonl"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(_scrub(record), ensure_ascii=False) + "\n")
        except Exception:
            logger.debug("local log write failed", exc_info=True)


logging_service = LoggingService()
