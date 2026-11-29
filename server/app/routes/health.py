from __future__ import annotations

import time

from fastapi import APIRouter

from app.config import settings
from app.services.firebase_service import firebase_service
from app.services.status_service import status_service

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    return {
        "ok": True,
        "service": "class-auto-reply-api",
        "version": settings.app_version,
        "environment": settings.app_env,
        "timezone": settings.timezone,
        "firebase": {
            "platform": firebase_service.platform_ready,
            "scheduler": firebase_service.scheduler_ready,
        },
        "timestamp": int(time.time() * 1000),
    }


@router.get("/status")
async def status() -> dict:
    """Live classification: healthy / slow / bad / no connection."""
    return status_service.live_status()
