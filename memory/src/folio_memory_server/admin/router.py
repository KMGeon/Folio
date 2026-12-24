"""상태·사용량·통계 (CONTRACTS §3 /stats · /profiles)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import Integer, cast, func, or_, select

from folio_memory_server.admin.auth import Principal
from folio_memory_server.db.models import Card, Chunk, Episode, Job, Page, Run, UsageRow
from folio_memory_server.shared.deps import principal
from folio_memory_server.shared.state import A

router = APIRouter()


@router.get("/health")
def health():
    with A().db.tx() as s:
        n = s.scalar(select(func.count()).select_from(Chunk))
    return {"ok": True, "chunks": n, "fake_models": A().settings.fake_models, "llm": A().can_think, "embed": A().can_embed}


@router.get("/api/memory/usage")
def usage(days: int = 30, p: Principal = Depends(principal)):
    U = UsageRow
    zone = ZoneInfo(A().settings.timezone)
    # 하루는 설정한 시간대로 자른다 (홈의 활동·스탠드업과 같은 날). 오늘을 포함해 days일.
    day = func.to_char(func.timezone(zone.key, U.created_at), "YYYY-MM-DD").label("day")
    start = datetime.combine(datetime.now(zone).date() - timedelta(days=days - 1), time.min, zone)
    with A().db.tx() as s:
        rows = [
            dict(r)
            for r in s.execute(
                select(
                    day,
                    U.provider,
                    U.model,
                    U.purpose,
                    func.count().label("calls"),
                    func.sum(U.input_tokens).label("input_tokens"),
                    func.sum(U.output_tokens).label("output_tokens"),
                    func.sum(cast(U.rate_limited, Integer)).label("rate_limited"),
                    func.round(func.avg(U.latency_ms)).label("avg_latency_ms"),
                )
                .where(or_(U.account == p.account, U.account.is_(None)), U.created_at >= start)
                .group_by(day, U.provider, U.model, U.purpose)
                .order_by(day.desc(), U.provider, U.model, U.purpose)
            ).mappings()
        ]
        job_rows = [
            dict(r)
            for r in s.execute(
                select(Job.kind, Job.status, func.count().label("n"))
                .where(Job.account == p.account)
                .group_by(Job.kind, Job.status)
                .order_by(Job.kind, Job.status)
            ).mappings()
        ]
    return {"usage": rows, "jobs": job_rows}


@router.get("/api/memory/stats")
def stats(p: Principal = Depends(principal)):
    acct, lock = p.account, p.profile
    ep_where = [Episode.account == acct] + ([Episode.profile == lock] if lock else [])
    page_where = [Page.account == acct, Page.status != "merged"] + ([Page.profile == lock] if lock else [])
    card_where = [Card.account == acct, Card.status == "pending"] + ([Card.profile == lock] if lock else [])
    run_where = [Run.account == acct, Run.status == "done"] + ([Run.profile == lock] if lock else [])
    with A().db.tx() as s:
        by_profile = {k: n for k, n in s.execute(select(Episode.profile, func.count()).where(*ep_where).group_by(Episode.profile))}
        by_kind = {k: n for k, n in s.execute(select(Episode.kind, func.count()).where(*ep_where).group_by(Episode.kind))}
        pages = s.scalar(select(func.count()).select_from(Page).where(*page_where)) or 0
        pending = s.scalar(select(func.count()).select_from(Card).where(*card_where)) or 0
        last_dream = s.scalar(select(func.max(Run.finished_at)).where(*run_where))
    return {
        "episodes": sum(by_profile.values()),
        "pages": pages,
        "by_profile": by_profile,
        "by_kind": by_kind,
        "pending_cards": pending,
        "last_dream_at": last_dream,
    }


@router.get("/api/memory/profiles")
def profiles(p: Principal = Depends(principal)):
    acct, lock = p.account, p.profile
    with A().db.tx() as s:
        ep: dict[str, int] = dict(
            s.execute(
                select(Episode.profile, func.count())
                .where(Episode.account == acct, *([Episode.profile == lock] if lock else []))
                .group_by(Episode.profile)
            ).all()
        )
        pg: dict[str, int] = {
            k: n
            for k, n in s.execute(
                select(Page.profile, func.count())
                .where(Page.account == acct, Page.status != "merged", Page.profile.is_not(None), *([Page.profile == lock] if lock else []))
                .group_by(Page.profile)
            )
            if k is not None
        }
    names: set[str] = set(ep) | set(pg) | ({lock} if lock else set())
    return {"profiles": [{"name": n, "episodes": ep.get(n, 0), "pages": pg.get(n, 0)} for n in sorted(names)]}
