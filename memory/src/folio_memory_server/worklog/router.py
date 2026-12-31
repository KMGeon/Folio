"""한 일 화면: 하루와 주 읽기, 하루 만들기."""

from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException

from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import principal
from folio_memory_server.shared.profile import ProfileError, check
from folio_memory_server.shared.state import A
from folio_memory_server.worklog import clock, service
from folio_memory_server.worklog.schemas import WorklogDay, WorklogWeek

router = APIRouter(prefix="/api/memory/worklog")

FIRST = date(2000, 1, 1)


def _day(day: date | None) -> date:
    today = clock.today(ZoneInfo(A().settings.timezone))
    d = day or today
    if d > today:
        raise HTTPException(422, "아직 오지 않은 날입니다")
    if d < FIRST:
        raise HTTPException(422, "2000년 전의 날은 볼 수 없습니다")
    return d


def _profile(p: Principal, profile: str | None) -> str | None:
    """볼 칸. 비면 모든 칸이고, 잠긴 토큰은 언제나 자기 칸이다."""
    if profile:
        try:
            check(profile)
        except ProfileError as e:
            raise HTTPException(422, str(e)) from e
        if p.profile and p.profile != profile:
            raise HTTPException(403, "profile locked")
    return p.profile or profile or None


@router.get("", response_model=WorklogDay)
def get_worklog(day: date | None = None, profile: str | None = None, p: Principal = Depends(principal)):
    return service.read_day(A(), p.account, _profile(p, profile), _day(day))


@router.get("/week", response_model=WorklogWeek)
def get_worklog_week(day: date | None = None, profile: str | None = None, p: Principal = Depends(principal)):
    return service.read_week(A(), p.account, _profile(p, profile), _day(day))


@router.post("/generate", response_model=WorklogDay)
def generate_worklog(day: date | None = None, profile: str | None = None, p: Principal = Depends(principal)):
    """작업을 넣고 기다리지 않는다. 화면이 하루를 다시 읽으며 끝나기를 기다린다."""
    app, mine, d = A(), _profile(p, profile), _day(day)
    service.request(app, p.account, mine, d)
    return service.read_day(app, p.account, mine, d)
