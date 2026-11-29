"""Command metadata: names, aliases, required role and description."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.security import ROLE_ADMIN, ROLE_USER


@dataclass(frozen=True)
class CommandSpec:
    name: str
    aliases: tuple[str, ...]
    scope: str            # "user" | "admin"
    summary: str
    usage: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def requires_admin(self) -> bool:
        return self.scope == ROLE_ADMIN


COMMANDS: list[CommandSpec] = [
    CommandSpec(
        "/오늘시간표", ("/todaytimetable",), ROLE_USER,
        "오늘의 시간표를 출력합니다.", "/오늘시간표",
    ),
    CommandSpec(
        "/이번주시간표", ("/thisweektimetable",), ROLE_USER,
        "이번 주 전체 시간표를 출력합니다.", "/이번주시간표",
    ),
    CommandSpec(
        "/다음주시간표", ("/nextweektimetable",), ROLE_USER,
        "다음 주 전체 시간표를 출력합니다.", "/다음주시간표",
    ),
    CommandSpec(
        "/스케줄", ("/schedule",), ROLE_USER,
        "등록된 숙제·수행평가 일정을 날짜순으로 출력합니다.", "/스케줄 [과목]",
    ),
    CommandSpec(
        "/시험범위", ("/exam",), ROLE_USER,
        "가장 가까운 시험의 시험 범위를 출력합니다.", "/시험범위",
    ),
    CommandSpec(
        "/help", ("/도움말",), ROLE_USER,
        "사용 가능한 명령어 목록을 출력합니다.", "/help",
    ),
    CommandSpec(
        "/printall", (), ROLE_ADMIN,
        "오늘 시간표와 전체 스케줄을 함께 출력합니다.", "/printall",
    ),
    CommandSpec(
        "/status", (), ROLE_ADMIN,
        "공기계 서버 상태를 확인합니다.", "/status",
    ),
    CommandSpec(
        "/setting", (), ROLE_ADMIN,
        "setting/{key} 에 저장된 링크 값을 출력합니다.", "/setting [key]",
    ),
    CommandSpec(
        "/update", (), ROLE_ADMIN,
        "pycomcigan 을 최신 버전으로 업데이트합니다.", "/update",
    ),
]

_LOOKUP: dict[str, CommandSpec] = {}
for spec in COMMANDS:
    _LOOKUP[spec.name.lower()] = spec
    for alias in spec.aliases:
        _LOOKUP[alias.lower()] = spec


def resolve(raw_command: str) -> CommandSpec | None:
    """Case-insensitive lookup; ignores trailing arguments."""
    token = (raw_command or "").strip().split()[0] if raw_command.strip() else ""
    return _LOOKUP.get(token.lower())


def all_commands() -> list[CommandSpec]:
    return list(COMMANDS)
