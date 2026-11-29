"""HTTP relay for Comcigan.

The existing timetable page (`web/timetable`) runs pycomcigan inside Pyodide and
therefore needs an HTTPS, CORS-enabled relay to reach Comcigan's HTTP servers
(comci.net:4082). This endpoint is that relay: it forwards only whitelisted
hosts and methods, never carries cookies, and caps both request and response
size.

Set `window.COMCIGAN_FETCH_RELAY` in the timetable page to
`<tunnel-url>/api/comcigan/fetch`.
"""
from __future__ import annotations

import base64
import logging
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import settings
from app.security import client_key, rate_limiter

logger = logging.getLogger(__name__)
router = APIRouter(tags=["comcigan"])

MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class RelayRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    method: str = Field("GET", max_length=8)
    headers: dict[str, str] = Field(default_factory=dict)
    bodyBase64: str | None = None


def _check_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="http/https URL만 중계할 수 있습니다.")
    host = (parsed.hostname or "").lower()
    allowed = [item.lower() for item in settings.comcigan_allowed_relay_hosts]
    if not any(host == item or host.endswith("." + item) for item in allowed):
        raise HTTPException(
            status_code=403,
            detail=f"허용되지 않은 호스트입니다: {host}",
        )


@router.post("/comcigan/fetch")
async def comcigan_fetch(payload: RelayRequest, request: Request) -> dict[str, Any]:
    key = client_key(request, "comcigan")
    if not rate_limiter.check(
        key, settings.comcigan_rate_limit_requests,
        settings.comcigan_rate_limit_window_seconds,
    ):
        raise HTTPException(status_code=429, detail="요청이 너무 많습니다. 잠시 뒤 다시 시도하세요.")

    _check_url(payload.url)
    method = payload.method.upper()
    if method not in ("GET", "POST"):
        raise HTTPException(status_code=400, detail="GET/POST만 지원합니다.")

    body = b""
    if payload.bodyBase64:
        try:
            body = base64.b64decode(payload.bodyBase64, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="요청 본문(base64)이 잘못되었습니다.") from exc
        if len(body) > settings.max_request_body_bytes:
            raise HTTPException(status_code=413, detail="요청 본문이 너무 큽니다.")

    # Only pass a minimal, safe header set upstream.
    upstream_headers = {
        key_name: value
        for key_name, value in (payload.headers or {}).items()
        if key_name.lower() in {"user-agent", "content-type", "referer", "accept"}
    }
    upstream_headers.setdefault("User-Agent", "class-auto-reply-relay/2.0")

    try:
        async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
            response = await client.request(
                method, payload.url, headers=upstream_headers, content=body or None
            )
    except Exception as exc:
        logger.warning("comcigan relay failed: %s", exc)
        raise HTTPException(status_code=502, detail="컴시간 서버에 연결하지 못했습니다.") from exc

    content = response.content
    if len(content) > MAX_RESPONSE_BYTES:
        content = content[:MAX_RESPONSE_BYTES]

    return {
        "status": response.status_code,
        "headers": {
            k: v for k, v in response.headers.items()
            if k.lower() in {"content-type", "content-length"}
        },
        "bodyBase64": base64.b64encode(content).decode("ascii"),
    }
