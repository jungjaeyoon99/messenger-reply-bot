"""Firebase Admin access for the two projects the class platform uses.

Decision (2026-11-29, made by the account owner):
  * both projects stay separate - two Firebase app instances
  * roles come from `roles/{uid}` only (admin / hrtc / cp);
    there is no fallback to the legacy `TeacherUID/{uid}` path

platform  : school-timetable-view
            roles, restrictions, autoReply, serverLogs, commandSettings,
            setting, deviceStatus, blockedUsers, timetableLogs
scheduler : school-scheduler-site
            schedules, SchedulerTS, SchedulerANCM  (existing class data)

Nothing is migrated between the projects; the scheduler project is read and
written at its existing paths only.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any

import firebase_admin
from firebase_admin import credentials, db

from app.config import settings
from app.security import normalize_role

logger = logging.getLogger(__name__)

PLATFORM_APP_NAME = "class-platform"    # school-timetable-view
SCHEDULER_APP_NAME = "class-scheduler"  # school-scheduler-site


class FirebaseService:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._apps: dict[str, firebase_admin.App] = {}
        self._init_errors: dict[str, str] = {}

    # ------------------------------------------------------------------
    @property
    def platform_ready(self) -> bool:
        return "platform" in self._apps

    @property
    def scheduler_ready(self) -> bool:
        return "scheduler" in self._apps

    @property
    def init_error(self) -> str:
        if not self._init_errors:
            return ""
        return "; ".join(f"{k}: {v}" for k, v in self._init_errors.items())

    def initialize(self) -> None:
        with self._lock:
            self._init_app(
                "platform",
                PLATFORM_APP_NAME,
                settings.platform_firebase_database_url,
                settings.platform_firebase_service_account_path,
            )
            self._init_app(
                "scheduler",
                SCHEDULER_APP_NAME,
                settings.scheduler_firebase_database_url,
                settings.scheduler_firebase_service_account_path,
            )

    def _init_app(self, kind: str, name: str, url: str, path: str) -> None:
        if not url or not path:
            message = f"{kind} Firebase 설정이 비어 있습니다 ({kind.upper()}_FIREBASE_*)."
            self._init_errors[kind] = message
            logger.warning(message)
            return
        try:
            self._apps[kind] = self._get_or_create_app(name, url, path)
            logger.info("%s Firebase ready (%s)", kind, url)
        except Exception as exc:
            self._init_errors[kind] = str(exc)
            logger.exception("%s Firebase initialization failed", kind)

    def _get_or_create_app(self, name: str, url: str, path: str) -> firebase_admin.App:
        try:
            return firebase_admin.get_app(name)
        except ValueError:
            pass
        cert_path = Path(path)
        if not cert_path.exists():
            raise FileNotFoundError(f"서비스 계정 파일이 없습니다: {path}")
        cred = credentials.Certificate(str(cert_path))
        return firebase_admin.initialize_app(cred, {"databaseURL": url}, name=name)

    # ------------------------------------------------------------------
    def _ref(self, path: str, kind: str = "platform"):
        app = self._apps.get(kind)
        if app is None:
            raise RuntimeError(
                f"Firebase '{kind}' 프로젝트가 초기화되지 않았습니다. "
                f"({self._init_errors.get(kind, '설정 없음')})"
            )
        return db.reference(path.strip("/"), app=app)

    def read(self, path: str, kind: str = "platform") -> Any:
        return self._ref(path, kind).get()

    def write(self, path: str, value: Any, kind: str = "platform") -> None:
        self._ref(path, kind).set(value)

    def update(self, path: str, value: dict[str, Any], kind: str = "platform") -> None:
        self._ref(path, kind).update(value)

    def push(self, path: str, value: dict[str, Any], kind: str = "platform") -> str:
        return self._ref(path, kind).push(value)

    def delete(self, path: str, kind: str = "platform") -> None:
        self._ref(path, kind).delete()

    def health(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for kind in ("platform", "scheduler"):
            started = time.perf_counter()
            try:
                self._ref(".info/connected", kind)
                self._ref("__healthcheck__", kind).get()
                result[kind] = {
                    "ok": True,
                    "latencyMs": round((time.perf_counter() - started) * 1000),
                }
            except Exception as exc:
                result[kind] = {"ok": False, "error": str(exc)[:200]}
        return result

    def verify_id_token(self, token: str) -> dict[str, Any]:
        """Verify a Firebase ID token issued by the platform project."""
        from firebase_admin import auth

        app = self._apps.get("platform")
        if app is None:
            raise RuntimeError("플랫폼 Firebase 프로젝트가 초기화되지 않았습니다.")
        return auth.verify_id_token(token, app=app, check_revoked=False)

    # ------------------------------------------------------------------
    # Roles  (platform project, roles/{uid} only)
    # ------------------------------------------------------------------
    def get_role(self, uid: str | None) -> str:
        if not uid:
            return ""
        try:
            return normalize_role(self.read(f"{settings.roles_path}/{uid}"))
        except Exception:
            logger.warning("roles/%s read failed", uid, exc_info=True)
            return ""

    # ------------------------------------------------------------------
    # Sanctions (platform project)
    # ------------------------------------------------------------------
    def get_restriction(self, uid: str | None) -> dict[str, Any] | None:
        if not uid:
            return None
        now_ms = int(time.time() * 1000)
        base = settings.restrictions_path

        banned = self._safe_read(f"{base}/banned/{uid}")
        if self._is_active(banned, now_ms):
            return {"kind": "banned", **(banned or {})}

        timeout = self._safe_read(f"{base}/timeout/{uid}")
        if self._is_active(timeout, now_ms):
            return {"kind": "timeout", **(timeout or {})}
        return None

    def _safe_read(self, path: str, kind: str = "platform") -> Any:
        try:
            return self.read(path, kind)
        except Exception:
            logger.warning("read failed: %s", path, exc_info=True)
            return None

    @staticmethod
    def _is_active(record: Any, now_ms: int) -> bool:
        if not isinstance(record, dict):
            return False
        if record.get("isActive") is False:
            return False
        expires = record.get("expiresAt")
        if isinstance(expires, (int, float)) and 0 < expires < now_ms:
            return False
        return True

    # ------------------------------------------------------------------
    # Existing scheduler data (scheduler project, paths preserved)
    # ------------------------------------------------------------------
    def list_schedules(self, include_deleted: bool = False) -> list[dict[str, Any]]:
        raw = self._safe_read(settings.schedules_path, "scheduler") or {}
        rows: list[dict[str, Any]] = []
        for key, value in raw.items():
            if not isinstance(value, dict):
                continue
            item = {"id": key, **value}
            if not include_deleted and self.is_deleted(item):
                continue
            rows.append(item)
        rows.sort(
            key=lambda item: (
                str(item.get("date") or ""),
                str(item.get("createdAt") or ""),
            )
        )
        return rows

    def list_exams(self, include_deleted: bool = False) -> list[dict[str, Any]]:
        raw = self._safe_read(settings.exam_root_path, "scheduler") or {}
        exams: list[dict[str, Any]] = []
        for exam_id, exam in raw.items():
            if not isinstance(exam, dict):
                continue
            if not include_deleted and self.is_deleted(exam):
                continue
            subjects = []
            for item_id, item in (exam.get("items") or {}).items():
                if not isinstance(item, dict):
                    continue
                if not include_deleted and self.is_deleted(item):
                    continue
                subjects.append({"id": item_id, **item})
            exams.append({"id": exam_id, **exam, "subjects": subjects})
        return exams

    def list_notices(self, include_deleted: bool = False) -> list[dict[str, Any]]:
        raw = self._safe_read(settings.notice_root_path, "scheduler") or {}
        rows: list[dict[str, Any]] = []
        for key, value in raw.items():
            if not isinstance(value, dict):
                continue
            item = {"id": key, **value}
            if not include_deleted and self.is_deleted(item):
                continue
            rows.append(item)
        return rows

    @staticmethod
    def is_deleted(item: dict[str, Any]) -> bool:
        # The live scheduler site writes `deleted`; the new spec uses `isDeleted`.
        return bool(item.get("deleted") or item.get("isDeleted"))

    # ------------------------------------------------------------------
    # Platform settings
    # ------------------------------------------------------------------
    def get_command_settings(self) -> dict[str, Any]:
        return self._safe_read(settings.command_settings_path) or {}

    def get_auto_reply_config(self) -> dict[str, Any]:
        return self._safe_read(settings.auto_reply_path) or {}

    def get_setting_link(self, key: str) -> Any:
        return self.read(f"{settings.setting_path}/{key}")

    def write_device_status(self, device_id: str, payload: dict[str, Any]) -> None:
        self.write(f"{settings.device_status_path}/{device_id}", payload)


firebase_service = FirebaseService()
