"""홈 화면의 하루: 스탠드업 읽기·만들기·고치기, 시간대별 기억 수."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import principal
from folio_memory_server.shared.profile import ProfileError, check
from folio_memory_server.shared.state import A
from folio_memory_server.standup import service
from folio_memory_server.standup.schemas import StandupIn

router = APIRouter(prefix="/api/memory")


def _day(day: date | None) -> date:
    today = service.today(A())
    d = day or today
    if d > today:
        raise HTTPException(422, "아직 오지 않은 날입니다")
    return d


@router.get("/standup")
def get_standup(day: date | None = None, p: Principal = Depends(principal)):
    d = _day(day)
    return {"day": d.isoformat(), "standup": service.get(A(), p.account, p.profile, d)}


@router.post("/standup/generate")
def generate_standup(day: date | None = None, p: Principal = Depends(principal)):
    d = _day(day)
    try:
        st = service.generate(A(), p.account, p.profile, d)
    except RuntimeError as e:  # 모델이 거절·잘림
        raise HTTPException(502, f"스탠드업을 만들지 못했습니다: {e}") from None
    return {"day": d.isoformat(), "standup": st}


@router.put("/standup")
def put_standup(b: StandupIn, day: date | None = None, p: Principal = Depends(principal)):
    d = _day(day)
    return {"day": d.isoformat(), "standup": service.save(A(), p.account, p.profile, d, b.model_dump())}


@router.get("/activity")
def get_activity(day: date | None = None, p: Principal = Depends(principal)):
    return service.activity(A(), p.account, p.profile, _day(day))


@router.get("/trend")
def get_trend(span: service.Span = "7d", profile: str | None = None, p: Principal = Depends(principal)):
    if profile:
        try:
            check(profile)
        except ProfileError as e:
            raise HTTPException(422, str(e)) from e
        if p.profile and p.profile != profile:
            raise HTTPException(403, "profile locked")
    return service.trend(A(), p.account, p.profile or profile, span)
