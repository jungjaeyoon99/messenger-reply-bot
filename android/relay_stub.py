#!/usr/bin/env python3
"""Test stub for the Android notification relay.

Reads a fake notification (or command-line arguments), sends it to
/api/commands/execute exactly like the Android app must, and prints the reply.

    python relay_stub.py --message "/오늘시간표" --chat-id testroom \
        --api-base http://127.0.0.1:8000 --api-key <secret>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request


def send(api_base: str, api_key: str, payload: dict) -> dict:
    url = api_base.rstrip("/") + "/api/commands/execute"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "X-API-Key": api_key},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"HTTP {exc.code}: {body}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Android relay stub")
    parser.add_argument("--api-base", default=os.getenv("API_BASE", "http://127.0.0.1:8000"))
    parser.add_argument("--api-key", default=os.getenv("API_SHARED_SECRET", ""))
    parser.add_argument("--chat-id", default="testroom")
    parser.add_argument("--chat-name", default="1-2 테스트방")
    parser.add_argument("--sender", default="테스트학생")
    parser.add_argument("--sender-uid", default=None)
    parser.add_argument("--message", default="/help")
    parser.add_argument("--json", default=None, help="JSON 파일에서 알림 객체 읽기")
    args = parser.parse_args(argv)

    if not args.api_key:
        print("API 키가 없습니다. --api-key 또는 API_SHARED_SECRET 환경변수를 설정하세요.", file=sys.stderr)
        return 2

    if args.json:
        with open(args.json, encoding="utf-8") as handle:
            payload = json.load(handle)
    else:
        payload = {
            "chatId": args.chat_id,
            "chatName": args.chat_name,
            "sender": args.sender,
            "senderUid": args.sender_uid,
            "message": args.message,
            "messageId": f"stub-{int(time.time() * 1000)}",
            "receivedAt": int(time.time() * 1000),
            "roomType": "group",
        }

    result = send(args.api_base, args.api_key, payload)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("reply"):
        print("\n--- reply that the Android app would send ---")
        print(result["reply"])
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
