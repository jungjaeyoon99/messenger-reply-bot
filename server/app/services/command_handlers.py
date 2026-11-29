"""KakaoTalk command handlers.

Every handler receives a CommandContext and returns a CommandResult. Handlers
never send messages themselves: the caller (routes/commands.py) decides how the
reply travels back to KakaoTalk through the Android relay.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable
from zoneinfo import ZoneInfo

from app.config import settings
from app.security import ROLE_ADMIN, can_open_panel
from app.services.command_registry import COMMANDS, CommandSpec, resolve
from app.services.comcigan_service import (
    ComciganError,
    ComciganInputError,
    UnsupportedTeacherTimetableError,
    comcigan_service,
)
from app.services.firebase_service import firebase_service
from app.services.status_service import status_service

logger = logging.getLogger(__name__)
KST = ZoneInfo(settings.timezone)

ACCESS_DENIED = (
    "Access Denied\n"
    "You don't have permission to execute this command.\n"
    "이 명령어를 실행할 권한이 없습니다."
)
UNKNOWN = (
    "알 수 없는 명령어입니다. /help 를 입력하면 사용 가능한 명령어를 볼 수 있습니다."
)

_update_lock = threading.Lock()
_update_state: dict[str, Any] = {"running": False, "startedAt": None, "result": None}


@dataclass
class CommandContext:
    raw: str
    command: str
    args: list[str]
    sender: str
    sender_uid: str | None
    role: str
    chat_id: str
    chat_name: str
    message_id: str | None = None
    now: dt.datetime = field(default_factory=lambda: dt.datetime.now(KST))


@dataclass
class CommandResult:
    ok: bool
    output: str
    access_granted: bool = True
    status: str = "success"
    stdout: str = ""
    stderr: str = ""


# ---------------------------------------------------------------- helpers
def _today(ctx: CommandContext) -> dt.date:
    return ctx.now.date()


def _week_dates(today: dt.date, week_num: int) -> list[dt.date]:
    monday = today - dt.timedelta(days=today.weekday())
    start = monday + dt.timedelta(days=7 * week_num)
    return [start + dt.timedelta(days=offset) for offset in range(5)]


def _timetable_settings() -> dict[str, Any]:
    config: dict[str, Any] = {}
    try:
        config = firebase_service.read("commandSettings/timetable") or {}
    except Exception:
        config = {}
    school = config.get("schoolName") or settings.comcigan_default_school_name
    return {
        "schoolName": school,
        "localCode": int(config.get("localCode") or settings.comcigan_local_code or 0),
        "schoolCode": int(config.get("schoolCode") or settings.comcigan_school_code or 0),
        "grade": int(config.get("grade") or 1),
        "classNum": int(config.get("classNum") or 2),
    }


def _fetch_week(week_num: int, target: dt.date | None = None) -> dict[str, Any]:
    config = _timetable_settings()
    return comcigan_service.get_timetable(
        school_name=config["schoolName"],
        local_code=config["localCode"],
        school_code=config["schoolCode"],
        week_num=week_num,
        grade=config["grade"],
        class_num=config["classNum"],
    )


def _day_lines(day: dict[str, Any]) -> list[str]:
    lessons = [lesson for lesson in day.get("lessons", []) if lesson.get("subject")]
    if not lessons:
        return ["  (수업 없음)"]
    lines = []
    for lesson in lessons:
        subject = lesson["subject"]
        suffix = " (변경)" if lesson.get("replaced") else ""
        lines.append(f"  {lesson['period']}교시: {subject}{suffix}")
    return lines


def _clip(text: str) -> str:
    limit = settings.command_max_output_chars
    if len(text) <= limit:
        return text
    return text[: limit - 40] + "\n…(출력이 길어 일부만 표시합니다)"


def _fmt_date(value: Any) -> str:
    return str(value or "")[:10]


# ---------------------------------------------------------------- commands
def cmd_timetable_week(ctx: CommandContext, week_num: int) -> CommandResult:
    data = _fetch_week(week_num)
    dates = _week_dates(_today(ctx), week_num)
    label = "이번 주" if week_num == 0 else "다음 주"
    lines = [f"📅 {data['schoolName']} {data['grade']}학년 {data['classNum']}반 — {label} 시간표"]
    if data.get("homeroom"):
        lines.append(f"담임: {data['homeroom']} / 자료 갱신: {data.get('updateDate', '정보 없음')}")
    for offset, day_date in enumerate(dates):
        day = data["days"][offset + 1] if offset + 1 < len(data["days"]) else {"lessons": []}
        weekday = "월화수목금"[offset]
        lines.append("")
        lines.append(f"[{day_date.month}/{day_date.day} ({weekday})]")
        lines.extend(_day_lines(day))
    return CommandResult(True, _clip("\n".join(lines)))


def cmd_today(ctx: CommandContext) -> CommandResult:
    today = _today(ctx)
    if today.weekday() >= 5:
        return CommandResult(
            True,
            f"📅 {today.month}월 {today.day}일은 "
            f"{'토' if today.weekday() == 5 else '일'}요일이라 시간표가 없습니다.",
        )
    data = _fetch_week(0)
    weekday_index = today.weekday() + 1
    day = data["days"][weekday_index] if weekday_index < len(data["days"]) else {"lessons": []}
    lines = [
        f"📅 {today.month}월 {today.day}일 ({'월화수목금'[today.weekday()]}) "
        f"{data['schoolName']} {data['grade']}학년 {data['classNum']}반",
    ]
    if data.get("homeroom"):
        lines.append(f"담임: {data['homeroom']}")
    lines.extend(_day_lines(day))
    return CommandResult(True, _clip("\n".join(lines)))


def cmd_schedule(ctx: CommandContext) -> CommandResult:
    subject_filter = ctx.args[0] if ctx.args else ""
    rows = firebase_service.list_schedules()
    if subject_filter:
        rows = [row for row in rows if subject_filter in str(row.get("subject") or "")]

    if not rows:
        return CommandResult(True, "등록된 숙제·일정이 없습니다.")

    today = _today(ctx)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(_fmt_date(row.get("date")), []).append(row)

    lines: list[str] = ["🗂 등록된 숙제·일정"]
    for date_key in sorted(grouped):
        items = grouped[date_key]
        try:
            target = dt.date.fromisoformat(date_key)
            delta = (target - today).days
            tag = "오늘" if delta == 0 else (f"D-{delta}" if delta > 0 else f"D+{-delta}")
            header_date = f"{target.month}/{target.day}"
        except ValueError:
            tag = ""
            header_date = date_key or "날짜 없음"
        lines.append("")
        lines.append(f"[{header_date}{' · ' + tag if tag else ''}]")
        for item in items:
            subject = item.get("subject") or "일반"
            title = item.get("content") or item.get("title") or ""
            lines.append(f"  • [{subject}] {title}")
            if item.get("description"):
                lines.append(f"    - {item['description']}")
            if item.get("link"):
                lines.append(f"    🔗 {item['link']}")
    return CommandResult(True, _clip("\n".join(lines)))


def cmd_exam(ctx: CommandContext) -> CommandResult:
    exams = firebase_service.list_exams()
    if not exams:
        return CommandResult(True, "등록된 시험 정보가 없습니다.")

    today = _today(ctx)
    dated: list[tuple[dt.date, dict[str, Any]]] = []
    undated: list[dict[str, Any]] = []
    for exam in exams:
        raw = exam.get("examDate") or exam.get("date")
        try:
            candidate = dt.date.fromisoformat(str(raw)[:10])
        except (TypeError, ValueError):
            undated.append(exam)
            continue
        if candidate >= today:
            dated.append((candidate, exam))

    if dated:
        date_value, exam = min(dated, key=lambda pair: pair[0])
        header = f"📝 {exam.get('examTitle', '시험')} — {date_value.month}/{date_value.day} (D-{(date_value - today).days})"
    else:
        exam = undated[0]
        header = (
            f"📝 {exam.get('examTitle', '시험')}\n"
            "(등록된 시험 날짜가 없어 가장 먼저 등록된 시험을 표시합니다)"
        )

    lines = [header]
    subjects = exam.get("subjects") or []
    if not subjects:
        lines.append("등록된 과목별 범위가 없습니다.")
    for item in subjects:
        lines.append("")
        lines.append(f"[{item.get('subject', '과목')}]")
        lines.append(str(item.get("rangeText") or "범위 미등록"))
        if item.get("link"):
            lines.append(f"🔗 {item['link']}")
    return CommandResult(True, _clip("\n".join(lines)))


def cmd_help(ctx: CommandContext) -> CommandResult:
    lines = ["📖 사용 가능한 명령어"]
    lines.append("")
    lines.append("[일반 명령어]")
    for spec in COMMANDS:
        if not spec.requires_admin:
            lines.append(f"  {spec.usage or spec.name} — {spec.summary}")
    lines.append("")
    lines.append("[관리자 명령어]")
    for spec in COMMANDS:
        if spec.requires_admin:
            lines.append(f"  {spec.usage or spec.name} — {spec.summary}")
    if not can_open_panel(ctx.role):
        lines.append("")
        lines.append("※ 관리자 명령어는 실제 관리자 권한이 확인된 사용자만 실행할 수 있습니다.")
    return CommandResult(True, "\n".join(lines))


def cmd_printall(ctx: CommandContext) -> CommandResult:
    today_result = cmd_today(ctx)
    schedule_result = cmd_schedule(ctx)
    return CommandResult(
        True,
        _clip(today_result.output + "\n\n" + schedule_result.output),
    )


def cmd_status(ctx: CommandContext) -> CommandResult:
    snapshot = status_service.live_status()
    lines = [
        f"🖥 서버 상태: {snapshot['status']}",
        f"  · {snapshot['reason']}",
        f"  · Firebase: {'정상' if snapshot['firebaseOk'] else '실패'}"
        + (f" ({snapshot['firebaseLatencyMs']}ms)" if snapshot.get("firebaseLatencyMs") is not None else ""),
    ]
    age = snapshot.get("heartbeatAgeMs")
    if age is not None:
        lines.append(f"  · 마지막 하트비트: {round(age / 1000)}초 전")
    if snapshot.get("lastError"):
        error = snapshot["lastError"]
        if isinstance(error, dict):
            lines.append(f"  · 마지막 오류: {error.get('message', '')}")
    lines.append(f"  · 로그 대기열: {snapshot['queue'].get('pending', 0)}건")
    return CommandResult(True, "\n".join(lines))


def cmd_setting(ctx: CommandContext) -> CommandResult:
    key = ctx.args[0] if ctx.args else ""
    if not key:
        try:
            configured = firebase_service.read(f"{settings.command_settings_path}/setting") or {}
            key = str(configured.get("defaultKey") or "default")
        except Exception:
            key = "default"
    try:
        value = firebase_service.read(f"{settings.setting_path}/{key}")
    except Exception as exc:
        return CommandResult(
            False, f"설정을 읽지 못했습니다: {exc}", status="error", stderr=str(exc)
        )
    if value is None:
        return CommandResult(
            False,
            f"{settings.setting_path}/{key} 에 값이 없습니다.",
            status="error",
        )
    if isinstance(value, dict):
        link = value.get("link") or value.get("url") or ""
        if not link:
            return CommandResult(
                False,
                f"{settings.setting_path}/{key} 에 link 값이 없습니다.",
                status="error",
            )
        return CommandResult(True, f"🔗 {key}: {link}")
    return CommandResult(True, f"🔗 {key}: {value}")


def cmd_update(ctx: CommandContext) -> CommandResult:
    """Run the single allowed maintenance action: `pip install -U pycomcigan`."""
    global _update_state
    if not _update_lock.acquire(blocking=False):
        return CommandResult(
            False,
            "이미 업데이트가 진행 중입니다. 완료 후 다시 시도하세요.",
            status="error",
        )
    try:
        _update_state = {"running": True, "startedAt": int(time.time() * 1000), "result": None}
        command = [sys.executable, "-m", "pip", "install", "-U", "pycomcigan"]
        logger.info("running maintenance update: %s", " ".join(command))
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=settings.command_update_timeout_seconds,
                env={**os.environ, "PIP_DISABLE_PIP_VERSION_CHECK": "1"},
            )
        except subprocess.TimeoutExpired as exc:
            _update_state = {"running": False, "result": "timeout"}
            return CommandResult(
                False,
                "update failed\n(시간 초과: pip 업데이트가 제한 시간 안에 끝나지 않았습니다.)",
                status="error",
                stderr=str(exc),
            )

        stdout, stderr = completed.stdout or "", completed.stderr or ""
        verify = subprocess.run(
            [sys.executable, "-c", "import pycomcigan; print(pycomcigan.__name__)"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        verified = verify.returncode == 0
        _update_state = {
            "running": False,
            "result": "succeed" if completed.returncode == 0 and verified else "failed",
        }
        if completed.returncode == 0 and verified:
            return CommandResult(True, "update succeed", stdout=stdout, stderr=stderr)
        return CommandResult(
            False,
            "update failed\n(pycomcigan 가 정상적으로 로드되지 않았습니다)",
            status="error",
            stdout=stdout,
            stderr=stderr + verify.stderr,
        )
    finally:
        _update_lock.release()


HANDLERS: dict[str, Callable[[CommandContext], CommandResult]] = {
    "/오늘시간표": cmd_today,
    "/todaytimetable": cmd_today,
    "/이번주시간표": lambda ctx: cmd_timetable_week(ctx, 0),
    "/thisweektimetable": lambda ctx: cmd_timetable_week(ctx, 0),
    "/다음주시간표": lambda ctx: cmd_timetable_week(ctx, 1),
    "/nextweektimetable": lambda ctx: cmd_timetable_week(ctx, 1),
    "/스케줄": cmd_schedule,
    "/schedule": cmd_schedule,
    "/시험범위": cmd_exam,
    "/exam": cmd_exam,
    "/help": cmd_help,
    "/도움말": cmd_help,
    "/printall": cmd_printall,
    "/status": cmd_status,
    "/setting": cmd_setting,
    "/update": cmd_update,
}


def dispatch(ctx: CommandContext) -> CommandResult:
    spec: CommandSpec | None = resolve(ctx.command)
    if spec is None:
        return CommandResult(True, UNKNOWN, status="unknown_command")

    if spec.requires_admin and ctx.role != ROLE_ADMIN:
        return CommandResult(
            False, ACCESS_DENIED, access_granted=False, status="denied"
        )

    handler = HANDLERS.get(ctx.command.lower())
    if handler is None:
        return CommandResult(True, UNKNOWN, status="unknown_command")

    try:
        return handler(ctx)
    except UnsupportedTeacherTimetableError as exc:
        return CommandResult(False, str(exc), status="unsupported")
    except ComciganInputError as exc:
        return CommandResult(False, str(exc), status="bad_request")
    except ComciganError as exc:
        return CommandResult(False, str(exc), status="upstream_error", stderr=str(exc))
    except Exception as exc:  # pragma: no cover - safety net
        logger.exception("command failed: %s", ctx.command)
        return CommandResult(
            False,
            "명령어 실행 중 오류가 발생했습니다. 잠시 뒤 다시 시도하세요.",
            status="error",
            stderr=str(exc),
        )
