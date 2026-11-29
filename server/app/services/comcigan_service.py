"""pycomcigan 1.4.1 wrapper used by the web API and the KakaoTalk commands.

Verified against pycomcigan 1.4.1 (PyPI, wheel inspected):

    from pycomcigan import TimeTable, get_school_code
    get_school_code("중계중")            -> [[지역코드, 지역명, 학교명, 학교코드], ...]
    TimeTable(학교명, local_code=0, school_code=0, week_num=0)
        .timetable[학년][반]             -> [day0(empty), day1..dayN]
        day = [TimeTableData(period, subject, teacher, replaced, original), ...]
        .homeroom(학년, 반)              -> 담임 선생님 이름
        .school_name / .local_name / .school_year / .update_date

There is NO teacher-by-teacher timetable API in this version. The
/api/teachers/timetable endpoint therefore returns a clear 501 error instead of
pretending the feature exists; docs/unverified.md explains the aggregation
alternative and why it is not enabled by default.
"""
from __future__ import annotations

import logging
import socket
import threading
import time
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)

DAY_NAMES = ["월", "화", "수", "목", "금", "토", "일"]


class ComciganError(Exception):
    """Base class for all Comcigan failures (mapped to HTTP 4xx/5xx)."""


class ComciganInputError(ComciganError):
    """The caller supplied invalid or ambiguous parameters."""


class ComciganUnavailableError(ComciganError):
    """The upstream Comcigan service could not be reached or parsed."""


class UnsupportedTeacherTimetableError(ComciganError):
    """pycomcigan 1.4.1 does not expose a per-teacher timetable."""


class _Cache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._data.get(key)
            if not entry:
                return None
            expires_at, value = entry
            if expires_at < time.time():
                self._data.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        ttl = settings.comcigan_cache_seconds
        if ttl <= 0:
            return
        with self._lock:
            self._data[key] = (time.time() + ttl, value)


class ComciganService:
    def __init__(self) -> None:
        self._cache = _Cache()
        # pycomcigan calls requests without a timeout; a default socket timeout
        # keeps a stuck upstream from freezing the whole API worker.
        try:
            socket.setdefaulttimeout(20)
        except Exception:  # pragma: no cover - platform dependent
            pass

    # ------------------------------------------------------------------
    @staticmethod
    def _import():
        try:
            from pycomcigan import TimeTable, get_school_code
        except ImportError as exc:  # pragma: no cover - environment issue
            raise ComciganUnavailableError(
                "pycomcigan 이 설치되어 있지 않습니다. Termux 에서 "
                "`pip install -r requirements.txt` 를 실행하세요."
            ) from exc
        return TimeTable, get_school_code

    def search_schools(self, name: str) -> list[dict[str, Any]]:
        name = (name or "").strip()
        if len(name) < 2:
            raise ComciganInputError("학교 이름을 2자 이상 입력하세요.")

        cached = self._cache.get(f"search:{name}")
        if cached is not None:
            return cached

        _, get_school_code = self._import()
        try:
            rows = get_school_code(name)
        except Exception as exc:
            logger.warning("comcigan school search failed: %s", exc)
            raise ComciganUnavailableError(
                "컴시간 서버에서 학교 검색에 실패했습니다. 잠시 뒤 다시 시도하세요."
            ) from exc

        result = [
            {
                "localCode": int(row[0]),
                "localName": str(row[1]),
                "schoolName": str(row[2]),
                "schoolCode": int(row[3]),
            }
            for row in rows
        ]
        self._cache.set(f"search:{name}", result)
        return result

    # ------------------------------------------------------------------
    def get_timetable(
        self,
        school_name: str,
        local_code: int = 0,
        school_code: int = 0,
        week_num: int = 0,
        grade: int = 1,
        class_num: int = 1,
    ) -> dict[str, Any]:
        school_name = (school_name or settings.comcigan_default_school_name).strip()
        if not school_name:
            raise ComciganInputError(
                "학교 이름이 필요합니다. .env 의 COMCIGAN_DEFAULT_SCHOOL_NAME 을 "
                "설정하거나 school 파라미터를 넘기세요."
            )
        if week_num not in (0, 1):
            raise ComciganInputError("week 는 0(이번 주) 또는 1(다음 주)이어야 합니다.")
        if not (1 <= grade <= 3):
            raise ComciganInputError("grade 는 1~3 사이여야 합니다.")
        if not (1 <= class_num <= 30):
            raise ComciganInputError("class 는 1~30 사이여야 합니다.")

        local_code = int(local_code or settings.comcigan_local_code or 0)
        school_code = int(school_code or settings.comcigan_school_code or 0)

        key = f"tt:{school_name}:{local_code}:{school_code}:{week_num}"
        cached = self._cache.get(key)
        if cached is None:
            cached = self._load_timetable(
                school_name, local_code, school_code, week_num
            )
            self._cache.set(key, cached)

        days = cached["days"]
        if grade >= len(days) or class_num >= len(days[grade]):
            raise ComciganInputError(
                f"{school_name} 의 {grade}학년 {class_num}반 시간표가 없습니다."
            )

        return {
            "schoolName": cached["schoolName"],
            "localName": cached["localName"],
            "schoolYear": cached["schoolYear"],
            "updateDate": cached["updateDate"],
            "weekNum": week_num,
            "grade": grade,
            "classNum": class_num,
            "homeroom": cached["homeroom"].get(f"{grade}-{class_num}", ""),
            "days": days[grade][class_num],
        }

    def _load_timetable(
        self, school_name: str, local_code: int, school_code: int, week_num: int
    ) -> dict[str, Any]:
        TimeTable, _ = self._import()
        try:
            table = TimeTable(
                school_name,
                local_code=local_code,
                school_code=school_code,
                week_num=week_num,
            )
        except Exception as exc:
            message = str(exc)
            logger.warning("comcigan timetable failed: %s", message)
            if "Multiple schools" in message:
                raise ComciganInputError(
                    "같은 이름의 학교가 여러 개입니다. 지역 코드나 학교 코드를 지정하세요."
                ) from exc
            if "School not found" in message:
                raise ComciganInputError(
                    f"'{school_name}' 학교를 찾을 수 없습니다."
                ) from exc
            raise ComciganUnavailableError(
                "컴시간 시간표를 가져오지 못했습니다. 잠시 뒤 다시 시도하세요."
            ) from exc

        days: list[list[list[dict[str, Any]]]] = []
        for grade_idx, grade_days in enumerate(table.timetable):
            grade_out: list[list[dict[str, Any]]] = []
            for class_days in grade_days:
                class_out: list[dict[str, Any]] = []
                for day_index, day in enumerate(class_days):
                    if day_index == 0:
                        class_out.append(
                            {"day": 0, "dayName": "", "lessons": []}
                        )
                        continue
                    lessons = [
                        {
                            "period": int(lesson.period),
                            "subject": str(lesson.subject or ""),
                            "teacher": str(lesson.teacher or ""),
                            "replaced": bool(getattr(lesson, "replaced", False)),
                            "original": (
                                str(lesson.original.subject or "")
                                if getattr(lesson, "original", None)
                                else None
                            ),
                        }
                        for lesson in day
                    ]
                    class_out.append(
                        {
                            "day": day_index,
                            "dayName": DAY_NAMES[day_index - 1]
                            if day_index - 1 < len(DAY_NAMES)
                            else str(day_index),
                            "lessons": lessons,
                        }
                    )
                grade_out.append(class_out)
            days.append(grade_out)

        homeroom: dict[str, str] = {}
        for grade in range(1, 4):
            for cls in range(1, 21):
                try:
                    name = table.homeroom(grade, cls)
                except Exception:
                    continue
                if name:
                    homeroom[f"{grade}-{cls}"] = name

        return {
            "schoolName": table.school_name,
            "localName": table.local_name,
            "schoolYear": table.school_year,
            "updateDate": str(table.update_date),
            "days": days,
            "homeroom": homeroom,
        }

    # ------------------------------------------------------------------
    def get_homeroom(
        self, school_name: str, grade: int, class_num: int,
        local_code: int = 0, school_code: int = 0,
    ) -> dict[str, Any]:
        data = self.get_timetable(
            school_name, local_code, school_code, 0, grade, class_num
        )
        return {
            "schoolName": data["schoolName"],
            "grade": grade,
            "classNum": class_num,
            "homeroom": data["homeroom"],
        }

    def get_teacher_timetable(self, *_: Any, **__: Any) -> dict[str, Any]:
        raise UnsupportedTeacherTimetableError(
            "pycomcigan 1.4.1 은 교사별 전체 시간표를 제공하지 않습니다. "
            "docs/unverified.md 의 '교사별 시간표' 항목을 참고하세요."
        )


comcigan_service = ComciganService()
