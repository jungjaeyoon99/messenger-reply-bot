"""Internal maintenance endpoints (shared-secret protected)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from app.config import settings
from app.security import require_api_key
from app.services import command_handlers
from app.services.firebase_service import firebase_service
from app.services.logging_service import logging_service
from app.services.queue_service import queue_service
from app.services.status_service import status_service

router = APIRouter(tags=["internal"], dependencies=[Depends(require_api_key)])


@router.get("/internal/status")
async def internal_status() -> dict[str, Any]:
    return {
        "ok": True,
        "status": status_service.live_status(),
        "firebase": firebase_service.health(),
        "queue": queue_service.stats(),
        "update": command_handlers._update_state,
    }


@router.post("/internal/heartbeat")
async def force_heartbeat() -> dict[str, Any]:
    return {"ok": status_service.heartbeat()}


@router.post("/internal/logs/flush")
async def flush_logs() -> dict[str, Any]:
    return {"ok": True, **logging_service.flush_queue()}


@router.get("/internal/logs")
async def recent_logs(limit: int = Query(20, ge=1, le=100)) -> dict[str, Any]:
    raw = firebase_service.read(settings.server_logs_path) or {}
    rows = []
    for log_id, value in raw.items():
        if isinstance(value, dict):
            rows.append({"logId": log_id, **value})
    rows.sort(key=lambda item: item.get("receivedAt") or 0, reverse=True)
    return {"ok": True, "count": len(rows), "logs": rows[:limit]}


@router.get("/internal/device")
async def device_status() -> dict[str, Any]:
    return {
        "ok": True,
        "device": firebase_service.read(f"{settings.device_status_path}/airgap-phone-1"),
    }
