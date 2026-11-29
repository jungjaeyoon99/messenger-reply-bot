from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

SERVER_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = SERVER_DIR.parent

load_dotenv(SERVER_DIR / ".env")
load_dotenv(PROJECT_DIR / ".env", override=False)


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return default if value is None else value.strip()


def _env_bool(name: str, default: bool = False) -> bool:
    return _env(name, str(default)).lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int | None = None) -> int:
    try:
        value = int(_env(name, str(default)))
    except ValueError:
        value = default
    if minimum is not None and value < minimum:
        value = minimum
    return value


def _env_list(name: str, default: str = "") -> list[str]:
    raw = _env(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


class Settings:
    """Environment-backed settings. Every value has a safe default."""

    def __init__(self) -> None:
        self.app_env = _env("APP_ENV", "development")
        self.app_name = _env("APP_NAME", "Class Auto Reply API")
        self.app_version = _env("APP_VERSION", "2.0.0")
        self.host = _env("HOST", "127.0.0.1")
        self.port = _env_int("PORT", 8000, 1)
        self.log_level = _env("LOG_LEVEL", "INFO")
        self.timezone = _env("TIMEZONE", "Asia/Seoul")

        self.app_data_dir = Path(_env("APP_DATA_DIR", str(PROJECT_DIR / ".data")))
        self.local_queue_db = Path(
            _env("LOCAL_QUEUE_DB", str(self.app_data_dir / "queue.sqlite3"))
        )
        self.local_log_dir = Path(
            _env("LOCAL_LOG_DIR", str(self.app_data_dir / "logs"))
        )

        # Platform project: school-timetable-view
        # (roles, restrictions, autoReply, serverLogs, commandSettings, setting,
        #  deviceStatus, blockedUsers, timetableLogs)
        self.platform_firebase_database_url = _env("PLATFORM_FIREBASE_DATABASE_URL")
        self.platform_firebase_service_account_path = _env(
            "PLATFORM_FIREBASE_SERVICE_ACCOUNT_PATH"
        )
        # Scheduler project: school-scheduler-site
        # (schedules, SchedulerTS, SchedulerANCM - existing class data)
        self.scheduler_firebase_database_url = _env("SCHEDULER_FIREBASE_DATABASE_URL")
        self.scheduler_firebase_service_account_path = _env(
            "SCHEDULER_FIREBASE_SERVICE_ACCOUNT_PATH"
        )

        self.api_shared_secret = _env("API_SHARED_SECRET")
        self.api_key_header = _env("API_KEY_HEADER", "X-API-Key")
        self.require_api_key = _env_bool("REQUIRE_API_KEY", True)
        self.forwarded_allow_ips = _env("FORWARDED_ALLOW_IPS", "127.0.0.1")

        self.rate_limit_requests = _env_int("RATE_LIMIT_REQUESTS", 60, 1)
        self.rate_limit_window_seconds = _env_int(
            "RATE_LIMIT_WINDOW_SECONDS", 60, 1
        )
        self.comcigan_rate_limit_requests = _env_int(
            "COMCIGAN_RATE_LIMIT_REQUESTS", 15, 1
        )
        self.comcigan_rate_limit_window_seconds = _env_int(
            "COMCIGAN_RATE_LIMIT_WINDOW_SECONDS", 60, 1
        )
        self.max_request_body_bytes = _env_int("MAX_REQUEST_BODY_BYTES", 65536, 1024)

        self.cors_origins = _env_list(
            "CORS_ORIGINS", "https://school.jjy0205.site,https://jjy0205.site"
        )

        self.comcigan_default_school_name = _env("COMCIGAN_DEFAULT_SCHOOL_NAME")
        self.comcigan_default_region = _env("COMCIGAN_DEFAULT_REGION")
        self.comcigan_cache_seconds = _env_int("COMCIGAN_CACHE_SECONDS", 300, 0)
        self.comcigan_local_code = _env_int("COMCIGAN_LOCAL_CODE", 0, 0)
        self.comcigan_school_code = _env_int("COMCIGAN_SCHOOL_CODE", 0, 0)
        self.comcigan_allowed_relay_hosts = _env_list(
            "COMCIGAN_ALLOWED_RELAY_HOSTS",
            "컴시간학생.kr,comcigan.com,www.comcigan.com",
        )

        self.messenger_bridge_url = _env(
            "MESSENGER_BRIDGE_URL", "http://127.0.0.1:8765"
        )
        self.messenger_bridge_token = _env("MESSENGER_BRIDGE_TOKEN")
        self.messenger_bridge_timeout_seconds = _env_int(
            "MESSENGER_BRIDGE_TIMEOUT_SECONDS", 5, 1
        )

        self.command_max_output_chars = _env_int("COMMAND_MAX_OUTPUT_CHARS", 3500, 200)
        self.command_log_stdout_max_chars = _env_int(
            "COMMAND_LOG_STDOUT_MAX_CHARS", 12000, 0
        )
        self.command_log_stderr_max_chars = _env_int(
            "COMMAND_LOG_STDERR_MAX_CHARS", 12000, 0
        )
        self.command_update_timeout_seconds = _env_int(
            "COMMAND_UPDATE_TIMEOUT_SECONDS", 900, 60
        )

        self.heartbeat_interval_seconds = _env_int("HEARTBEAT_INTERVAL_SECONDS", 30, 5)
        self.heartbeat_stale_seconds = _env_int("HEARTBEAT_STALE_SECONDS", 120, 10)
        self.slow_response_ms = _env_int("SLOW_RESPONSE_MS", 1500, 1)
        self.bad_response_ms = _env_int("BAD_RESPONSE_MS", 5000, 1)

        self.schedules_path = _env("SCHEDULES_PATH", "schedules")
        self.exam_root_path = _env("EXAM_ROOT_PATH", "SchedulerTS")
        self.notice_root_path = _env("NOTICE_ROOT_PATH", "SchedulerANCM")
        self.roles_path = _env("ROLES_PATH", "roles")
        self.server_logs_path = _env("SERVER_LOGS_PATH", "serverLogs")
        self.device_status_path = _env("DEVICE_STATUS_PATH", "deviceStatus")
        self.restrictions_path = _env("RESTRICTIONS_PATH", "restrictions")
        self.auto_reply_path = _env("AUTO_REPLY_PATH", "autoReply")
        self.command_settings_path = _env("COMMAND_SETTINGS_PATH", "commandSettings")
        self.setting_path = _env("SETTING_PATH", "setting")

        # Rows allowed inside /api/comcigan/fetch. Only these are proxied.
        self.comcigan_relay_paths = (
            "/app/",  # comcigan mobile web app endpoints
        )


settings = Settings()
