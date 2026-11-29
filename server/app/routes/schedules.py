"""Schedule CRUD written through the server.

Why the server: the class schedules live in the school-scheduler-site project,
which cannot read `roles/{uid}` from the platform project inside its own Security
Rules. The server verifies the caller's Firebase ID token (platform project),
reads the role, and writes to the scheduler project with the Admin SDK.
"""
from __future__ import annotations

import datetime as dt
import logging
import time
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import settings
from app.security import can_manage_schedules
from app.services.auth_guard import CurrentUser, get_current_user
from app.services.firebase_service import firebase_service

logger = logging.getLogger(__name__)
router = APIRouter(tags=["schedules"])
KST = ZoneInfo(settings.timezone)


class SchedulePayload(BaseModel):
    date: str = Field(..., min_length=8, max_length=10)
    subject: str = Field("일반", max_length=40)
    content: str = Field(..., min_length=1, max_length=500)
    description: str = Field("", max_length=2000)
    link: str = Field("", max_length=1000)
    priority: str = Field("medium", max_length=20)


def _now_ms() -> int:
    return int(time.time() * 1000)


def _paths(schedule_id: str = "") -> str:
    base = settings.schedules_path
    return f"{base}/{schedule_id}" if schedule_id else base


@router.get("/schedules")
async def list_schedules(
    includeDeleted: bool = Query(False),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    if includeDeleted and not user.is_admin:
        raise HTTPException(status_code=403, detail="삭제된 일정은 관리자만 볼 수 있습니다.")
    try:
        rows = firebase_service.list_schedules(include_deleted=includeDeleted)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"일정을 읽지 못했습니다: {exc}") from exc
    return {"ok": True, "count": len(rows), "schedules": rows}


@router.post("/schedules")
async def create_schedule(
    payload: SchedulePayload,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    # Any signed-in class member may add a schedule. Only edits of other
    # people's schedules need a staff role (admin / hrtc / cp).
    record = payload.model_dump()
    record.update(
        {
            "authorUid": user.uid,
            "authorEmail": user.email,
            "authorName": (user.email.split("@")[0] if user.email else "학생"),
            "createdAt": dt.datetime.now(KST).isoformat(timespec="seconds"),
            "deleted": False,
            "isDeleted": False,
            "deletedAt": None,
            "deletedBy": None,
        }
    )
    try:
        new_id = firebase_service.push(_paths(), record, kind="scheduler")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"일정 저장에 실패했습니다: {exc}") from exc
    return {"ok": True, "id": new_id, "schedule": {"id": new_id, **record}}


@router.patch("/schedules/{schedule_id}")
async def update_schedule(
    schedule_id: str,
    payload: SchedulePayload,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        current = firebase_service.read(_paths(schedule_id), kind="scheduler")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"일정을 읽지 못했습니다: {exc}") from exc
    if not isinstance(current, dict):
        raise HTTPException(status_code=404, detail="일정을 찾을 수 없습니다.")
    if current.get("authorUid") != user.uid and not can_manage_schedules(user.role):
        raise HTTPException(status_code=403, detail="이 일정을 수정할 권한이 없습니다.")

    update = payload.model_dump()
    update.update(
        {
            "updatedAt": dt.datetime.now(KST).isoformat(timespec="seconds"),
            "updatedBy": user.uid,
        }
    )
    try:
        firebase_service.update(_paths(schedule_id), update, kind="scheduler")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"일정 수정에 실패했습니다: {exc}") from exc
    return {"ok": True, "id": schedule_id, "schedule": {**current, **update, "id": schedule_id}}


@router.delete("/schedules/{schedule_id}")
async def delete_schedule(
    schedule_id: str,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        current = firebase_service.read(_paths(schedule_id), kind="scheduler")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"일정을 읽지 못했습니다: {exc}") from exc
    if not isinstance(current, dict):
        raise HTTPException(status_code=404, detail="일정을 찾을 수 없습니다.")
    if current.get("authorUid") != user.uid and not can_manage_schedules(user.role):
        raise HTTPException(status_code=403, detail="이 일정을 삭제할 권한이 없습니다.")

    stamp = dt.datetime.now(KST).isoformat(timespec="seconds")
    try:
        firebase_service.update(
            _paths(schedule_id),
            {"deleted": True, "isDeleted": True, "deletedAt": stamp, "deletedBy": user.uid},
            kind="scheduler",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"일정 삭제에 실패했습니다: {exc}") from exc
    return {"ok": True, "id": schedule_id, "softDeleted": True, "deletedAt": stamp}


@router.post("/schedules/{schedule_id}/restore")
async def restore_schedule(
    schedule_id: str,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="복구는 관리자만 할 수 있습니다.")
    try:
        firebase_service.update(
            _paths(schedule_id),
            {"deleted": False, "isDeleted": False, "deletedAt": None, "deletedBy": None},
            kind="scheduler",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"복구에 실패했습니다: {exc}") from exc
    return {"ok": True, "id": schedule_id, "restored": True}
