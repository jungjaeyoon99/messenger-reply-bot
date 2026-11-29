"""Firebase ID token guard for browser calls that need server-side authority."""
from __future__ import annotations

import logging

from fastapi import Header, HTTPException, status

from app.services.firebase_service import firebase_service

logger = logging.getLogger(__name__)


class CurrentUser:
    def __init__(self, uid: str, email: str, role: str) -> None:
        self.uid = uid
        self.email = email
        self.role = role

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def get_current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인이 필요합니다.",
        )
    token = authorization.split(" ", 1)[1].strip()
    try:
        decoded = firebase_service.verify_id_token(token)
    except Exception as exc:
        logger.info("ID token verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인 정보가 만료되었습니다. 다시 로그인하세요.",
        ) from exc

    uid = decoded.get("uid") or decoded.get("user_id") or decoded.get("sub")
    if not uid:
        raise HTTPException(status_code=401, detail="토큰에 UID가 없습니다.")

    role = firebase_service.get_role(uid)
    return CurrentUser(uid=uid, email=decoded.get("email", ""), role=role)
