from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.services.firebase_service import firebase_service
from app.services.queue_service import queue_service
from app.services.status_service import status_service

from app.routes import (
    health,
    timetable,
    comcigan,
    commands,
    internal,
    schedules,
)


logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger("class_auto_reply")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s", settings.app_name)

    try:
        queue_service.initialize()
        logger.info("Local log queue initialized")
    except Exception:
        logger.exception("Local log queue initialization failed")

    try:
        firebase_service.initialize()
        logger.info("Firebase initialization completed")
    except Exception:
        logger.exception(
            "Firebase initialization failed. "
            "The API will start in degraded mode."
        )

    status_service.start()

    yield

    status_service.stop()
    logger.info("Stopping %s", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Termux-hosted class automation API. "
        "Firebase and Android messenger bridge are separate services."
    ),
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-API-Key",
        "X-Request-ID",
    ],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_timing_middleware(
    request: Request,
    call_next,
):
    started = time.perf_counter()
    response = None

    try:
        response = await call_next(request)
        return response
    finally:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)

        if response is not None:
            response.headers["X-Response-Time-Ms"] = str(elapsed_ms)

        logger.info(
            "http method=%s path=%s status=%s duration_ms=%s",
            request.method,
            request.url.path,
            response.status_code if response else "error",
            elapsed_ms,
        )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
):
    return JSONResponse(
        status_code=422,
        content={
            "ok": False,
            "error": "validation_error",
            "message": "요청 데이터 형식이 올바르지 않습니다.",
            "details": exc.errors(),
            "path": request.url.path,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
):
    logger.exception(
        "Unhandled API exception: %s %s",
        request.method,
        request.url.path,
    )

    return JSONResponse(
        status_code=500,
        content={
            "ok": False,
            "error": "internal_server_error",
            "message": "서버 내부 오류가 발생했습니다.",
        },
    )


@app.get("/", tags=["system"])
async def root() -> dict[str, Any]:
    return {
        "service": "class-auto-reply-api",
        "name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "timezone": settings.timezone,
        "status": "running",
    }


@app.get("/api/version", tags=["system"])
async def version() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "version": settings.app_version,
    }


app.include_router(health.router, prefix="/api")
app.include_router(timetable.router, prefix="/api")
app.include_router(comcigan.router, prefix="/api")
app.include_router(commands.router, prefix="/api")
app.include_router(internal.router, prefix="/api")
app.include_router(schedules.router, prefix="/api")
