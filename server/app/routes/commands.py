"""KakaoTalk command intake (called by the Android relay app)."""
from __future__ import annotations

import datetime as dt
import logging
import time
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.adapters.messenger import messenger
from app.config import settings
from app.security import client_key, rate_limiter, require_api_key
from app.services import command_handlers
from app.services.command_handlers import CommandContext, CommandResult
from app.services.command_registry import COMMANDS
from app.services.firebase_service import firebase_service
from app.services.logging_service import logging_service

logger = logging.getLogger(__name__)
router = APIRouter(tags=["commands"])
KST = ZoneInfo(settings.timezone)


class IncomingMessage(BaseModel):
    chatId: str = Field(..., max_length=200)
    chatName: str = Field("", max_length=200)
    sender: str = Field("", max_length=200)
    senderUid: str | None = Field(None, max_length=200)
    message: str = Field(..., max_length=2000)
    messageId: str | None = Field(None, max_length=200)
    receivedAt: int | None = None
    roomType: str = Field("group", max_length=20)


def _config_flag(entry: Any) -> bool:
    if isinstance(entry, dict):
        if entry.get("isActive") is False or entry.get("isDeleted") is True:
            return False
        return True
    return bool(entry)


def _auto_reply_decision(chat_id: str, sender: str) -> tuple[bool, str]:
    """(allowed, reason) based on autoReply/* configuration."""
    try:
        config = firebase_service.get_auto_reply_config() or {}
    except Exception as exc:
        logger.warning("autoReply config read failed: %s", exc)
        config = {}

    if config.get("enabled") is False:
        return False, "auto_reply_disabled"

    today = dt.datetime.now(KST).strftime("%Y%m%d")
    excluded_dates = config.get("excludedDates") or {}
    if isinstance(excluded_dates, dict) and _config_flag(excluded_dates.get(today)):
        return False, "excluded_date"
    if isinstance(excluded_dates, list) and today in {str(item) for item in excluded_dates}:
        return False, "excluded_date"

    allowed_chats = config.get("allowedChats") or {}
    if allowed_chats:
        keys = set(allowed_chats.keys())
        names = {
            str(value.get("displayName"))
            for value in allowed_chats.values()
            if isinstance(value, dict) and value.get("displayName")
        }
        active = {
            key for key, value in allowed_chats.items() if _config_flag(value)
        }
        if chat_id not in active and chat_id not in keys.union(names):
            return False, "chat_not_allowed"

    excluded_users = config.get("excludedUsers") or {}
    for key, value in (excluded_users.items() if isinstance(excluded_users, dict) else []):
        if not _config_flag(value):
            continue
        target = value.get("identifier") if isinstance(value, dict) else None
        if key in (chat_id, sender) or target in (chat_id, sender):
            return False, "excluded_user"

    return True, "allowed"


@router.get("/commands")
async def list_commands() -> dict[str, Any]:
    return {
        "ok": True,
        "commands": [
            {
                "name": spec.name,
                "aliases": list(spec.aliases),
                "scope": spec.scope,
                "summary": spec.summary,
                "usage": spec.usage or spec.name,
            }
            for spec in COMMANDS
        ],
    }


@router.post("/commands/execute", dependencies=[Depends(require_api_key)])
async def execute(payload: IncomingMessage, request: Request) -> dict[str, Any]:
    if not rate_limiter.check(
        client_key(request, "commands"),
        settings.rate_limit_requests,
        settings.rate_limit_window_seconds,
    ):
        raise HTTPException(status_code=429, detail="요청이 너무 많습니다.")

    text = (payload.message or "").strip()
    command = text.split()[0] if text else ""

    record = logging_service.build(
        command=command,
        sender=payload.sender,
        chat_id=payload.chatId,
        chat_name=payload.chatName,
        received_at=payload.receivedAt,
        sender_uid=payload.senderUid,
        message_id=payload.messageId,
    )

    # Not a command at all -> do nothing, do not log every chat message.
    if not command.startswith("/"):
        return {"ok": True, "handled": False, "reason": "not_a_command"}

    allowed, reason = _auto_reply_decision(payload.chatId, payload.sender)
    if not allowed:
        record = logging_service.finish(
            record, status="skipped", error=reason, access_granted=None
        )
        logging_service.save(record)
        return {"ok": True, "handled": False, "reason": reason, "logId": record["logId"]}

    role = firebase_service.get_role(payload.senderUid) if payload.senderUid else ""
    restriction = firebase_service.get_restriction(payload.senderUid) if payload.senderUid else None
    if restriction:
        result = CommandResult(
            False,
            "이 계정은 현재 이용이 제한되어 명령어를 실행할 수 없습니다.",
            access_granted=False,
            status="restricted",
        )
    else:
        context = CommandContext(
            raw=text,
            command=command,
            args=text.split()[1:],
            sender=payload.sender,
            sender_uid=payload.senderUid,
            role=role,
            chat_id=payload.chatId,
            chat_name=payload.chatName,
            message_id=payload.messageId,
            now=dt.datetime.now(KST),
        )
        started = time.perf_counter()
        record["executedAt"] = int(time.time() * 1000)
        result = command_handlers.dispatch(context)
        record["durationMsInternal"] = round((time.perf_counter() - started) * 1000)

    record = logging_service.finish(
        record,
        status=result.status,
        stdout=result.stdout or (result.output if result.ok else ""),
        stderr=result.stderr,
        error="" if result.ok else result.output,
        access_granted=result.access_granted,
    )
    logging_service.save(record)

    reply: dict[str, Any] | None = None
    if result.access_granted:
        reply = messenger.send_reply(payload.chatId, result.output, payload.messageId)

    return {
        "ok": result.ok,
        "handled": True,
        "status": result.status,
        "reply": result.output,
        "replySent": bool(reply and reply.get("ok")),
        "replyResult": reply,
        "role": role,
        "accessGranted": result.access_granted,
        "logId": record["logId"],
    }
