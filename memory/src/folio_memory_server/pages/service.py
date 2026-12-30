"""2계층 페이지 읽기와 고정. 본문을 쓰는 일은 드림(dream.py)과 카드(cards.py)만 한다."""

from __future__ import annotations

from sqlalchemy import func, literal, or_, select, update

from folio_memory_server.db.models import Episode, EpisodeMark, Page, PageHistory, to_dict


def _scope(profile: str, reads_shared: bool):
    """요청 profile + (공용 읽기 키면) 공용 페이지."""
    return or_(Page.profile == profile, literal(reads_shared) & Page.profile.is_(None))


def _visible(lock: str | None, reads_shared: bool, page_profile: str | None) -> bool:
    if page_profile is None:
        return reads_shared
    return lock is None or lock == page_profile


def list_pages(
    app, account: str, profile: str, reads_shared: bool, *, type: str | None = None, status: str | None = None, repo: str | None = None
) -> list[dict]:
    q = (
        select(
            Page.id,
            Page.profile,
            Page.type,
            Page.slug,
            Page.repo,
            Page.title,
            Page.summary,
            Page.status,
            Page.version,
            Page.pinned,
            Page.updated_at,
        )
        .where(Page.account == account, _scope(profile, reads_shared))
        .order_by(Page.updated_at.desc())
    )
    if type:
        q = q.where(Page.type == type)
    if status:
        q = q.where(Page.status == status)
    if repo:
        q = q.where(Page.repo == repo)
    with app.db.tx() as s:
        return [dict(r) for r in s.execute(q).mappings()]


def history(app, account: str, lock: str | None, reads_shared: bool, page_id: int, version: int | None = None) -> dict | None:
    """페이지와 그 판들 (version을 주면 그 판만). 없거나 볼 수 없는 페이지면 None."""
    H = PageHistory
    with app.db.tx() as s:
        page = s.scalar(select(Page).where(Page.id == page_id, Page.account == account))
        if page is None or not _visible(lock, reads_shared, page.profile):
            return None
        q = (
            select(H.version, H.change, H.previous_current, H.fact_changed_at, H.run_id, H.card_id, H.created_at)
            .where(H.page_id == page_id)
            .order_by(H.version.desc())
        )
        if version is not None:
            q = q.where(H.version == version)
        return {"page": to_dict(page), "history": [dict(r) for r in s.execute(q).mappings()]}


def pin(app, account: str, page_id: int, pinned: bool) -> int | None:
    """고정하거나 푼다. 없는 페이지면 None."""
    with app.db.tx() as s:
        return s.scalar(update(Page).where(Page.id == page_id, Page.account == account).values(pinned=pinned).returning(Page.id))


def get(app, account: str, profile: str, reads_shared: bool, type: str, slug: str) -> dict | None:
    """페이지 하나와 최근 변경 10개, 근거 노트 20개. 자기 profile의 것이 공용보다 먼저다. 없으면 None."""
    with app.db.tx() as s:
        page = s.scalar(
            select(Page)
            .where(Page.account == account, Page.type == type, Page.slug == slug, _scope(profile, reads_shared))
            .order_by(Page.profile.asc().nulls_last())
            .limit(1)
        )
        if page is None:
            return None
        hist = s.execute(
            select(PageHistory.version, PageHistory.change, PageHistory.created_at)
            .where(PageHistory.page_id == page.id)
            .order_by(PageHistory.version.desc())
            .limit(10)
        ).mappings()
        evidence = s.execute(
            select(Episode.id, Episode.kind, Episode.body, func.coalesce(Episode.occurred_at, Episode.received_at).label("at"))
            .join(EpisodeMark, EpisodeMark.episode_id == Episode.id)
            .where(EpisodeMark.page_id == page.id)
            .order_by(Episode.id.desc())
            .limit(20)
        ).mappings()
        return {"page": to_dict(page), "history": [dict(r) for r in hist], "evidence": [dict(r) for r in evidence]}
