from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.services.comcigan_service import (
    ComciganError,
    ComciganInputError,
    UnsupportedTeacherTimetableError,
    comcigan_service,
)

router = APIRouter(tags=["timetable"])


def _handle(exc: Exception) -> HTTPException:
    if isinstance(exc, UnsupportedTeacherTimetableError):
        return HTTPException(status_code=501, detail=str(exc))
    if isinstance(exc, ComciganInputError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, ComciganError):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=500, detail="시간표 처리 중 오류가 발생했습니다.")


@router.get("/schools")
async def search_schools(name: str = Query(..., min_length=2)) -> dict[str, Any]:
    try:
        rows = comcigan_service.search_schools(name)
    except Exception as exc:
        raise _handle(exc) from exc
    return {"ok": True, "count": len(rows), "schools": rows}


@router.get("/timetable")
async def timetable(
    school: str | None = None,
    localCode: int = 0,
    schoolCode: int = 0,
    grade: int = 1,
    **params: Any,
) -> dict[str, Any]:
    class_num = int(params.get("class") or params.get("classNum") or 1)
    week = int(params.get("week") or 0)
    try:
        data = comcigan_service.get_timetable(
            school_name=school or "",
            local_code=localCode,
            school_code=schoolCode,
            week_num=week,
            grade=grade,
            class_num=class_num,
        )
    except Exception as exc:
        raise _handle(exc) from exc
    return {"ok": True, "data": data}


@router.get("/timetable/week")
async def timetable_week(
    school: str | None = None,
    localCode: int = 0,
    schoolCode: int = 0,
    grade: int = 1,
    week: int = 0,
    **params: Any,
) -> dict[str, Any]:
    class_num = int(params.get("class") or params.get("classNum") or 1)
    try:
        data = comcigan_service.get_timetable(
            school_name=school or "",
            local_code=localCode,
            school_code=schoolCode,
            week_num=week,
            grade=grade,
            class_num=class_num,
        )
    except Exception as exc:
        raise _handle(exc) from exc
    return {
        "ok": True,
        "schoolName": data["schoolName"],
        "grade": grade,
        "classNum": class_num,
        "week": week,
        "homeroom": data["homeroom"],
        "days": data["days"][1:],
    }


@router.get("/teachers")
async def homeroom(
    school: str | None = None,
    grade: int = 1,
    **params: Any,
) -> dict[str, Any]:
    class_num = int(params.get("class") or params.get("classNum") or 1)
    try:
        data = comcigan_service.get_homeroom(
            school or "", grade, class_num,
            int(params.get("localCode") or 0),
            int(params.get("schoolCode") or 0),
        )
    except Exception as exc:
        raise _handle(exc) from exc
    return {"ok": True, "data": data}


@router.get("/teachers/timetable")
async def teacher_timetable() -> dict[str, Any]:
    """Not supported by pycomcigan 1.4.1 - returns 501 on purpose."""
    raise HTTPException(
        status_code=501,
        detail=(
            "pycomcigan 1.4.1 은 교사별 전체 시간표를 제공하지 않습니다. "
            "교시별 담당 교사 이름과 담임 정보만 사용할 수 있습니다."
        ),
    )
