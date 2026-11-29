"""Smoke tests that run without Firebase credentials.

Firebase is replaced with in-memory stubs, so these tests prove routing,
authorisation, command dispatch and logging flow - NOT the live database
contracts (those need the real service account files).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("API_SHARED_SECRET", "test-secret")
os.environ.setdefault("REQUIRE_API_KEY", "true")

SERVER_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVER_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.firebase_service import firebase_service  # noqa: E402

HEADERS = {"X-API-Key": "test-secret"}

SCHEDULES = {
    "s1": {
        "date": "2026-12-01",
        "subject": "수학",
        "content": "문제집 20~30번",
        "description": "",
        "link": "",
        "authorUid": "uid-student",
        "authorName": "student",
        "createdAt": "2026-11-29T10:00:00.000Z",
        "deleted": False,
    },
    "s2": {
        "date": "2026-11-20",
        "subject": "영어",
        "content": "지워진 일정",
        "deleted": True,
    },
}
EXAMS = {
    "e1": {
        "examTitle": "2학기 기말고사",
        "examDate": "2026-12-09",
        "items": {
            "i1": {"subject": "수학", "rangeText": "1단원~3단원", "deleted": False}
        },
    }
}


SCHED_STORE: dict[str, dict] = {}


def _patch_firebase() -> None:
    firebase_service.get_role = lambda uid: {"admin-uid": "admin", "cp-uid": "cp"}.get(uid, "")
    firebase_service.get_restriction = lambda uid: None
    firebase_service.get_auto_reply_config = lambda: {}
    firebase_service.list_schedules = lambda include_deleted=False: [
        {"id": "s1", **SCHEDULES["s1"]}
    ]
    firebase_service.list_exams = lambda include_deleted=False: [
        {"id": "e1", **{k: v for k, v in EXAMS["e1"].items() if k != "items"},
         "subjects": [{"id": "i1", **EXAMS["e1"]["items"]["i1"]}]}
    ]
    firebase_service.read = lambda path, kind="platform": None
    firebase_service.write = lambda path, value, kind="platform": None
    firebase_service.write_device_status = lambda device_id, payload: None

    # --- auth + scheduler store ---
    def verify(token: str) -> dict:
        if token == "admin-token":
            return {"uid": "admin-uid", "email": "admin@jjy0205.site"}
        if token == "student-token":
            return {"uid": "uid-student", "email": "student@jjy0205.site"}
        if token == "other-token":
            return {"uid": "uid-other", "email": "other@jjy0205.site"}
        raise ValueError("invalid token")

    def read(path: str, kind: str = "platform"):
        if kind == "scheduler" and path.startswith("schedules/"):
            return SCHED_STORE.get(path.split("/", 1)[1])
        return None

    def push(path: str, value: dict, kind: str = "platform") -> str:
        new_id = f"new{len(SCHED_STORE) + 1}"
        SCHED_STORE[new_id] = dict(value)
        return new_id

    def update(path: str, value: dict, kind: str = "platform") -> None:
        if kind == "scheduler" and path.startswith("schedules/"):
            key = path.split("/", 1)[1]
            SCHED_STORE.setdefault(key, {}).update(value)

    firebase_service.verify_id_token = verify
    firebase_service.read = read
    firebase_service.push = push
    firebase_service.update = update


def _client() -> TestClient:
    session = TestClient(app)
    session.__enter__()
    return session


def main() -> int:
    _patch_firebase()
    failures = 0
    client = _client()

    def check(name: str, condition: bool, extra: str = "") -> None:
        nonlocal failures
        status = "PASS" if condition else "FAIL"
        if not condition:
            failures += 1
        print(f"[{status}] {name} {extra}")

    health = client.get("/api/health")
    check("health 200", health.status_code == 200, str(health.json()))

    missing_key = client.post(
        "/api/commands/execute",
        json={"chatId": "c1", "sender": "친구", "message": "/help"},
    )
    check("missing api key blocked", missing_key.status_code == 401, str(missing_key.status_code))

    help_resp = client.post(
        "/api/commands/execute",
        headers=HEADERS,
        json={"chatId": "c1", "chatName": "1-2", "sender": "민수", "message": "/help"},
    )
    help_json = help_resp.json()
    check("help handled", help_resp.status_code == 200 and help_json["handled"], str(help_json)[:160])
    check("help lists commands", "오늘시간표" in help_json["reply"])

    admin_denied = client.post(
        "/api/commands/execute",
        headers=HEADERS,
        json={"chatId": "c1", "sender": "민수", "senderUid": "cp-uid", "message": "/status"},
    ).json()
    check("cp blocked from admin command", admin_denied["accessGranted"] is False and admin_denied["status"] == "denied")

    admin_ok = client.post(
        "/api/commands/execute",
        headers=HEADERS,
        json={"chatId": "c1", "sender": "선생님", "senderUid": "admin-uid", "message": "/status"},
    ).json()
    check("admin allowed", admin_ok["handled"] and admin_ok["status"] == "success", str(admin_ok)[:160])

    unknown = client.post(
        "/api/commands/execute",
        headers=HEADERS,
        json={"chatId": "c1", "sender": "민수", "message": "/없는명령"},
    ).json()
    check("unknown command answered", unknown["handled"] and unknown["status"] == "unknown_command")

    schedule = client.post(
        "/api/commands/execute",
        headers=HEADERS,
        json={"chatId": "c1", "sender": "민수", "message": "/스케줄"},
    ).json()
    check("schedule shows existing data", "문제집 20~30번" in schedule["reply"] and "지워진 일정" not in schedule["reply"])

    exam = client.post(
        "/api/commands/execute",
        headers=HEADERS,
        json={"chatId": "c1", "sender": "민수", "message": "/시험범위"},
    ).json()
    check("exam range shown", "1단원~3단원" in exam["reply"], str(exam["reply"])[:120])

    not_command = client.post(
        "/api/commands/execute",
        headers=HEADERS,
        json={"chatId": "c1", "sender": "민수", "message": "안녕"},
    ).json()
    check("plain message ignored", not_command["handled"] is False)

    teacher = client.get("/api/teachers/timetable")
    check("teacher timetable 501", teacher.status_code == 501)

    # ---------------- schedule API ----------------
    no_token = client.get("/api/schedules")
    check("schedules need a token", no_token.status_code == 401)

    created = client.post(
        "/api/schedules",
        headers={**HEADERS, "Authorization": "Bearer student-token"},
        json={"date": "2026-12-05", "subject": "과학", "content": "실험 보고서",
              "description": "", "link": "", "priority": "high"},
    )
    created_json = created.json()
    new_id = created_json.get("id")
    check("student can create a schedule", created.status_code == 200 and bool(new_id),
          str(created_json)[:140])
    check("create stores author uid", SCHED_STORE.get(new_id, {}).get("authorUid") == "uid-student")

    foreign_edit = client.patch(
        f"/api/schedules/{new_id}",
        headers={**HEADERS, "Authorization": "Bearer other-token"},
        json={"date": "2026-12-06", "subject": "과학", "content": "남의 일정 수정",
              "description": "", "link": "", "priority": "low"},
    )
    check("other user cannot edit", foreign_edit.status_code == 403, str(foreign_edit.status_code))

    staff_edit = client.patch(
        f"/api/schedules/{new_id}",
        headers={**HEADERS, "Authorization": "Bearer admin-token"},
        json={"date": "2026-12-06", "subject": "과학", "content": "관리자 수정",
              "description": "", "link": "", "priority": "low"},
    )
    check("admin can edit any schedule", staff_edit.status_code == 200)

    deleted = client.delete(
        f"/api/schedules/{new_id}",
        headers={**HEADERS, "Authorization": "Bearer student-token"},
    )
    check("delete is soft", deleted.status_code == 200 and SCHED_STORE[new_id].get("isDeleted") is True
          and SCHED_STORE[new_id].get("deleted") is True)

    restore_denied = client.post(
        f"/api/schedules/{new_id}/restore",
        headers={**HEADERS, "Authorization": "Bearer student-token"},
    )
    check("only admin restores", restore_denied.status_code == 403)

    restored = client.post(
        f"/api/schedules/{new_id}/restore",
        headers={**HEADERS, "Authorization": "Bearer admin-token"},
    )
    check("admin restores", restored.status_code == 200 and SCHED_STORE[new_id].get("isDeleted") is False)

    client.__exit__(None, None, None)
    print()
    print("FAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
