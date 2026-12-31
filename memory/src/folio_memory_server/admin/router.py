"""상태·사용량·통계 (CONTRACTS §3 /stats · /profiles)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import Integer, cast, exists, func, or_, select
from sqlalchemy.orm import Session

from folio_memory_server.admin.auth import Principal
from folio_memory_server.db.models import Card, Chunk, Episode, EpisodeMark, Job, Page, RawLine, Run, UsageRow
from folio_memory_server.pages import marks
from folio_memory_server.shared.deps import principal
from folio_memory_server.shared.state import A

router = APIRouter()
SKIPPED_DAYS = 7  # 추출이 버린 노트를 이 기간만큼 거슬러 센다 (응답 칸 이름 skipped_notes_7d)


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


def _job_scope(acct: str, lock: str | None) -> list:
    """이 호출자가 볼 수 있는 작업의 조건.

    작업 표에는 profile 열이 없다. 잠긴 키에는 payload에 그 칸이 적힌 작업(드림·지우기)과
    그 칸의 줄이 있는 세션의 추출만 보인다. 칸이 없는 작업(색인 다시 만들기)은 보이지 않는다."""
    if not lock:
        return [Job.account == acct]
    has_line = exists().where(RawLine.account == acct, RawLine.session_id == Job.payload["session_id"].astext, RawLine.profile == lock)
    return [Job.account == acct, or_(Job.payload["profile"].astext == lock, has_line)]


def _left_behind(s: Session, acct: str, lock: str | None, lease_seconds: int) -> dict:
    """뒤 작업(추출·드림)이 조용히 남긴 것. 숫자가 늘면 사실이 빠지고 있거나 정리가 멈춘 것이다."""
    mine = [Episode.profile == lock] if lock else []
    held = exists().where(EpisodeMark.episode_id == Episode.id, EpisodeMark.outcome == "held")
    closed = exists().where(EpisodeMark.episode_id == Episode.id, marks.closed())
    job_where = _job_scope(acct, lock)
    this_week = Job.finished_at > func.now() - timedelta(days=SKIPPED_DAYS)
    # 드림 실행 표시에는 심장박동이 없다. 임대 시간보다 오래 실행 중이면 작업자가 죽어 표시만 남은 것으로 본다
    stale = [Run.account == acct, Run.status == "running", Run.started_at < func.now() - timedelta(seconds=lease_seconds)]
    stale += [Run.profile == lock] if lock else []
    # 결과를 남기기 전(0010 전)에 끝난 추출은 result가 비어 있어 더해지지 않는다
    skipped = select(func.sum(Job.result["skipped"].as_integer())).where(*job_where, Job.kind == "extract", this_week)
    return {
        "held_notes": s.scalar(select(func.count()).select_from(Episode).where(Episode.account == acct, *mine, held)) or 0,
        # 보류 가운데 닫힌 것: 드림이 더는 다시 읽지 않아 사람이 봐야 한다
        "closed_held_notes": s.scalar(select(func.count()).select_from(Episode).where(Episode.account == acct, *mine, closed)) or 0,
        "skipped_notes_7d": s.scalar(skipped) or 0,
        "failed_jobs": s.scalar(select(func.count()).select_from(Job).where(*job_where, Job.status == "failed")) or 0,
        "stale_dream_runs": s.scalar(select(func.count()).select_from(Run).where(*stale)) or 0,
    }


@router.get("/api/memory/stats")
def stats(p: Principal = Depends(principal)):
    app = A()
    acct, lock = p.account, p.profile
    ep_where = [Episode.account == acct] + ([Episode.profile == lock] if lock else [])
    page_where = [Page.account == acct, Page.status != "merged"] + ([Page.profile == lock] if lock else [])
    card_where = [Card.account == acct, Card.status == "pending"] + ([Card.profile == lock] if lock else [])
    run_where = [Run.account == acct, Run.status == "done"] + ([Run.profile == lock] if lock else [])
    to_review = [*page_where, ~Page.pinned, or_(Page.reviewed_at.is_(None), Page.updated_at > Page.reviewed_at)]
    with app.db.tx() as s:
        by_profile = {k: n for k, n in s.execute(select(Episode.profile, func.count()).where(*ep_where).group_by(Episode.profile))}
        by_kind = {k: n for k, n in s.execute(select(Episode.kind, func.count()).where(*ep_where).group_by(Episode.kind))}
        pages = s.scalar(select(func.count()).select_from(Page).where(*page_where)) or 0
        pending = s.scalar(select(func.count()).select_from(Card).where(*card_where)) or 0
        last_dream = s.scalar(select(func.max(Run.finished_at)).where(*run_where, Run.kind == "dream"))
        last_review = s.scalar(select(func.max(Run.finished_at)).where(*run_where, Run.kind == "review"))
        waiting = s.scalar(select(func.count()).select_from(Page).where(*to_review)) or 0
        left = _left_behind(s, acct, lock, app.settings.job_lease_seconds)
    return {
        "episodes": sum(by_profile.values()),
        "pages": pages,
        "by_profile": by_profile,
        "by_kind": by_kind,
        "pending_cards": pending,
        "last_dream_at": last_dream,
        "last_review_at": last_review,
        "pages_to_review": waiting,  # 고쳤거나 한 번도 보지 않아 돌아보기를 기다리는 페이지
        **left,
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
