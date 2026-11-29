"""Authentication, authorisation and rate limiting helpers."""
from __future__ import annotations

import hmac
import threading
import time
from collections import defaultdict, deque

from fastapi import Header, HTTPException, Request, status

from app.config import settings


# ---------------------------------------------------------------
# Internal API authentication (Android relay / admin tooling)
# ---------------------------------------------------------------
def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias=None),
) -> None:
    """Validate the shared secret sent by the Android relay.

    The expected header name is configurable (default X-API-Key). The value is
    compared in constant time and never logged.
    """
    if not settings.require_api_key:
        return

    expected = settings.api_shared_secret
    if not expected or expected.startswith("CHANGE_THIS"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="서버 API 키가 설정되지 않았습니다. .env 의 API_SHARED_SECRET 을 설정하세요.",
        )

    provided = request.headers.get(settings.api_key_header) or x_api_key or ""
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="유효하지 않은 API 키입니다.",
        )


# ---------------------------------------------------------------
# Simple in-process sliding-window rate limiter
# ---------------------------------------------------------------
class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: int) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            while bucket and now - bucket[0] > window:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True


rate_limiter = RateLimiter()


def client_key(request: Request, prefix: str = "") -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return f"{prefix}:{forwarded.split(',')[0].strip()}"
    client = request.client.host if request.client else "unknown"
    return f"{prefix}:{client}"


# ---------------------------------------------------------------
# Role helpers
# ---------------------------------------------------------------
ROLE_ADMIN = "admin"
ROLE_HRTC = "hrtc"
ROLE_CP = "cp"
ROLE_USER = "user"

# Which roles may edit/delete every schedule.
SCHEDULE_MANAGERS = {ROLE_ADMIN, ROLE_HRTC, ROLE_CP}
# Which roles may open the admin panel / log tab / messenger settings.
PANEL_ROLES = {ROLE_ADMIN}
# hrtc may time out students only; admin may do everything.
TIMEOUT_ROLES = {ROLE_ADMIN, ROLE_HRTC}
BAN_ROLES = {ROLE_ADMIN}


def can_manage_schedules(role: str) -> bool:
    return role in SCHEDULE_MANAGERS


def can_open_panel(role: str) -> bool:
    return role in PANEL_ROLES


def can_timeout(role: str) -> bool:
    return role in TIMEOUT_ROLES


def can_ban(role: str) -> bool:
    return role in BAN_ROLES


def is_staff(role: str) -> bool:
    return role in {ROLE_ADMIN, ROLE_HRTC, ROLE_CP}


def normalize_role(value) -> str:
    """Accept both `roles/{uid} = "admin"` and `roles/{uid} = {"role": "admin"}`."""
    if isinstance(value, str):
        return value.strip().lower()
    if isinstance(value, dict):
        for key in ("role", "value", "name"):
            inner = value.get(key)
            if isinstance(inner, str) and inner.strip():
                return inner.strip().lower()
    return ""
