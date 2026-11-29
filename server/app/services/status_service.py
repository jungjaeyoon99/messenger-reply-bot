"""Device heartbeat and Server Status classification (Healthy/Slow/Bad/No Connection)."""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

from app.config import settings
from app.services.firebase_service import firebase_service
from app.services.queue_service import queue_service

logger = logging.getLogger(__name__)

DEVICE_ID = "airgap-phone-1"
STARTED_AT = int(time.time() * 1000)

STATUS_HEALTHY = "healthy"
STATUS_SLOW = "slow"
STATUS_BAD = "bad"
STATUS_NO_CONNECTION = "no connection"


class StatusService:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last_error: dict[str, Any] | None = None
        self._last_heartbeat_ok: bool | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    def record_error(self, message: str, where: str = "") -> None:
        with self._lock:
            self._last_error = {
                "message": str(message)[:500],
                "where": where,
                "at": int(time.time() * 1000),
            }

    def clear_error(self) -> None:
        with self._lock:
            self._last_error = None

    @property
    def last_error(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._last_error) if self._last_error else None

    # ------------------------------------------------------------------
    def _metrics(self) -> dict[str, Any]:
        metrics: dict[str, Any] = {
            "python": True,
            "uptimeSeconds": int((time.time() * 1000 - STARTED_AT) / 1000),
            "pid": os.getpid(),
        }
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("MemAvailable:"):
                        metrics["memAvailableMb"] = int(line.split()[1]) // 1024
                        break
        except Exception:
            pass
        try:
            with open("/proc/loadavg", "r", encoding="utf-8") as handle:
                metrics["loadAvg1"] = float(handle.read().split()[0])
        except Exception:
            pass
        # Battery requires termux-api; intentionally optional (docs/unverified.md).
        return metrics

    def heartbeat(self) -> bool:
        payload = {
            "status": STATUS_HEALTHY,
            "updatedAt": int(time.time() * 1000),
            "startedAt": STARTED_AT,
            "deviceId": DEVICE_ID,
            "appVersion": settings.app_version,
            "services": {
                "api": True,
                "firebase": firebase_service.platform_ready,
                "tunnel": None,  # determined by the outside caller, not the phone
            },
            "lastError": self.last_error,
            "metrics": self._metrics(),
        }
        try:
            firebase_service.write_device_status(DEVICE_ID, payload)
            self._last_heartbeat_ok = True
            return True
        except Exception as exc:
            self._last_heartbeat_ok = False
            self.record_error(str(exc), "heartbeat")
            logger.warning("heartbeat failed: %s", exc)
            return False

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.heartbeat()
            self._stop.wait(settings.heartbeat_interval_seconds)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="heartbeat", daemon=True)
        self._thread.start()
        logger.info("heartbeat thread started (every %ss)", settings.heartbeat_interval_seconds)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        logger.info("heartbeat thread stopped")

    # ------------------------------------------------------------------
    def live_status(self) -> dict[str, Any]:
        """Classify the current state from stored heartbeat + live Firebase read."""
        now = int(time.time() * 1000)
        stored: dict[str, Any] | None = None
        firebase_ok = firebase_service.platform_ready
        firebase_latency_ms: int | None = None

        if firebase_ok:
            started = time.perf_counter()
            try:
                stored = firebase_service.read(f"{settings.device_status_path}/{DEVICE_ID}")
                firebase_latency_ms = round((time.perf_counter() - started) * 1000)
            except Exception as exc:
                firebase_ok = False
                self.record_error(str(exc), "status read")

        last_update = int((stored or {}).get("updatedAt") or 0)
        age_ms = now - last_update if last_update else None
        stale = age_ms is None or age_ms > settings.heartbeat_stale_seconds * 1000

        if not firebase_ok:
            status = STATUS_BAD
            reason = "Firebase 연결 또는 읽기에 실패했습니다."
        elif stored is None or stale:
            status = STATUS_NO_CONNECTION
            reason = (
                "공기계 하트비트가 "
                f"{settings.heartbeat_stale_seconds}초 이상 갱신되지 않았습니다."
            )
        elif (firebase_latency_ms or 0) >= settings.bad_response_ms:
            status = STATUS_BAD
            reason = "API 응답이 심하게 지연되고 있습니다."
        elif (firebase_latency_ms or 0) >= settings.slow_response_ms or \
                (stored or {}).get("status") in {STATUS_SLOW, STATUS_BAD}:
            status = STATUS_SLOW
            reason = "일부 기능이 지연되거나 저하되어 있습니다."
        else:
            status = STATUS_HEALTHY
            reason = "정상 작동 중입니다."

        return {
            "status": status,
            "reason": reason,
            "checkedAt": now,
            "heartbeatAgeMs": age_ms,
            "heartbeatStaleSeconds": settings.heartbeat_stale_seconds,
            "firebaseOk": firebase_ok,
            "firebaseLatencyMs": firebase_latency_ms,
            "device": stored,
            "lastError": self.last_error or (stored or {}).get("lastError"),
            "queue": queue_service.stats(),
        }


status_service = StatusService()
