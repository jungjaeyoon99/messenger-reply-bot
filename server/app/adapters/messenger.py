"""KakaoTalk relay adapter.

The Python server cannot read KakaoTalk notifications by itself: that requires
an Android app with NotificationListenerService (and RemoteInput for replies).
This module is the boundary between the server and that app.

Contract (see docs/android-bridge.md):

  Android -> server   POST {MESSENGER_BRIDGE_URL_INBOUND or /api/commands/execute}
                      X-API-Key: <API_SHARED_SECRET>
                      {"chatId", "chatName", "sender", "senderUid", "message",
                       "messageId", "receivedAt"}

  server -> Android   POST {MESSENGER_BRIDGE_URL}/reply
                      Authorization: Bearer <MESSENGER_BRIDGE_TOKEN>
                      {"chatId", "messageId", "text"}

The Android app must reply through the notification's own RemoteInput action;
"send a new message" is NOT guaranteed and is out of scope.
"""
from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class MessengerAdapter(Protocol):
    def available(self) -> bool: ...

    def send_reply(self, chat_id: str, text: str, message_id: str | None = None) -> dict[str, Any]: ...


class HttpBridgeMessenger:
    """Talks to the Android relay app over localhost / LAN HTTP."""

    def available(self) -> bool:
        return bool(settings.messenger_bridge_url)

    def send_reply(self, chat_id: str, text: str, message_id: str | None = None) -> dict[str, Any]:
        if not self.available():
            return {"ok": False, "error": "bridge_url_missing"}
        url = settings.messenger_bridge_url.rstrip("/") + "/reply"
        headers = {"Content-Type": "application/json"}
        if settings.messenger_bridge_token:
            headers["Authorization"] = f"Bearer {settings.messenger_bridge_token}"
        payload = {"chatId": chat_id, "messageId": message_id, "text": text}
        try:
            response = httpx.post(
                url,
                json=payload,
                headers=headers,
                timeout=settings.messenger_bridge_timeout_seconds,
            )
            ok = 200 <= response.status_code < 300
            return {
                "ok": ok,
                "status": response.status_code,
                "body": response.text[:300],
            }
        except Exception as exc:
            logger.warning("messenger bridge reply failed: %s", exc)
            return {"ok": False, "error": str(exc)}


class NullMessenger:
    """Used when no Android relay is configured (development / tests)."""

    def available(self) -> bool:
        return False

    def send_reply(self, chat_id: str, text: str, message_id: str | None = None) -> dict[str, Any]:
        logger.info("[dry-run reply] %s -> %s", chat_id, text[:200])
        return {"ok": False, "error": "not_configured", "dryRun": True}


def get_messenger() -> MessengerAdapter:
    return HttpBridgeMessenger() if settings.messenger_bridge_url else NullMessenger()


messenger: MessengerAdapter = get_messenger()
