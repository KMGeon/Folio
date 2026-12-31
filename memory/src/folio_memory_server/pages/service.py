"""페이지(2층) 읽기와 고정, 브리프(3층) 화면과 직접 고치기. 페이지 본문을 쓰는 일은 드림(dream.py)과 카드(cards.py)만 한다."""

from __future__ import annotations

from sqlalchemy import func, literal, or_, select, update

from folio_memory_server.db.models import Episode, EpisodeMark, Page, PageHistory, to_dict
from folio_memory_server.pages import briefs, cards, marks, profile_store
from folio_memory_server.pages.schemas import BRIEF_LIMIT, SHARED
from folio_memory_server.providers.llm.schemas import PROFILE_LIMIT
from folio_memory_server.shared.app import App


def _scope(profile: str, reads_shared: bool):
    """요청 profile + (공용 읽기 키면) 공용 페이지."""
    return or_(Page.profile == profile, literal(reads_shared) & Page.profile.is_(None))


def _visible(lock: str | None, reads_shared: bool, page_profile: str | None) -> bool:
    if page_profile is None:
        return reads_shared
    return lock is None or lock == page_profile


def list_pages(
    app: App, account: str, profile: str, reads_shared: bool, *, type: str | None = None, status: str | None = None, repo: str | None = None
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


def history(app: App, account: str, lock: str | None, reads_shared: bool, page_id: int, version: int | None = None) -> dict | None:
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


def pin(app: App, account: str, page_id: int, pinned: bool) -> int | None:
    """고정하거나 푼다. 없는 페이지면 None. 풀면 고정해 둔 동안 넣지 못한 노트를 다음 드림이 다시 읽게 한다."""
    with app.db.tx() as s:
        pid = s.scalar(update(Page).where(Page.id == page_id, Page.account == account).values(pinned=pinned).returning(Page.id))
        if pid is not None and not pinned:
            marks.reread_after_unpin(s, pid)
        return pid


def get(app: App, account: str, profile: str, reads_shared: bool, type: str, slug: str) -> dict | None:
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


# ── 브리프 ──


def brief_overview(app: App, account: str, *, with_body: bool) -> list[dict]:
    """브리프 화면의 칸 전부: 공용 + 에이전트 칸 (없는 칸은 빈 본문, 0판). with_body가 아니면 본문을 비운다.

    limit: 칸마다 쓸 수 있는 글자 수. 나 프로필이 시작된 공용 칸은 PROFILE_LIMIT이다."""
    with app.db.tx() as s:
        shared_limit = PROFILE_LIMIT if profile_store.started(s, account) else BRIEF_LIMIT
        have = briefs.latest(s, account) if with_body else {}
        names = [SHARED, *briefs.agents(s, account, have)]
        by = briefs.editors(s, list(have.values()))
        out = []
        for n in names:
            b = have.get(n)
            out.append(
                {
                    "scope": n,
                    "body": b.body if b else "",
                    "version": b.version if b else 0,
                    "limit": shared_limit if n == SHARED else BRIEF_LIMIT,
                    "approved_at": b.approved_at if b else None,
                    "edited_by": by.get(b.id) if b else None,
                }
            )
    return out


def write_brief(app: App, account: str, scope: str, body: str, *, agent: str | None, base_version: int | None) -> dict:
    """칸 하나를 직접 고친다: 카드 한 장으로 남기고 바로 반영한다. 반영되지 않은 카드는 남기지 않는다.

    반영할 수 없으면 cards.CardError가 그대로 올라간다."""
    with app.db.tx() as s:
        cid = briefs.edit_card(s, account, scope, body, agent=agent, base_version=base_version)
    applied = False
    try:
        out = cards.decide(app, account, cid, True)
        applied = out["status"] == "applied"
        return out
    finally:
        if not applied:
            with app.db.tx() as s:
                cards.discard(s, cid)
