"""2계층 페이지 읽기 (쓰기는 드림과 카드만, 사람은 고정만), 1계층 브리프, 카드."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, literal, or_, select, update

from folio_memory_server.admin.auth import Principal
from folio_memory_server.db.models import Card, Episode, EpisodeMark, Page, PageHistory, to_dict
from folio_memory_server.pages import briefs, cards, marks, profile_store
from folio_memory_server.pages.schemas import BRIEF_LIMIT, SHARED, BriefIn
from folio_memory_server.providers.llm.schemas import PROFILE_LIMIT
from folio_memory_server.shared.deps import admin, principal, resolve
from folio_memory_server.shared.state import A

router = APIRouter(prefix="/api/memory")


def _scope(p: Principal, prof: str):
    """요청 profile + (공용 읽기 키면) 공용 페이지."""
    return or_(Page.profile == prof, literal(p.reads_shared) & Page.profile.is_(None))


def _visible(p: Principal, page_profile: str | None) -> bool:
    if page_profile is None:
        return p.reads_shared
    return p.profile is None or p.profile == page_profile


@router.get("/pages")
def list_pages(
    profile: str | None = None,
    repo: str | None = None,
    type: str | None = None,
    status: str | None = None,
    p: Principal = Depends(principal),
):
    prof = resolve(p, profile, repo)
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
        .where(Page.account == p.account, _scope(p, prof))
        .order_by(Page.updated_at.desc())
    )
    if type:
        q = q.where(Page.type == type)
    if status:
        q = q.where(Page.status == status)
    if repo:
        q = q.where(Page.repo == repo)
    with A().db.tx() as s:
        return {"profile": prof, "pages": [dict(r) for r in s.execute(q).mappings()]}


@router.get("/pages/{page_id:int}/history")
def page_history(page_id: int, version: int | None = None, p: Principal = Depends(principal)):
    H = PageHistory
    with A().db.tx() as s:
        page = s.scalar(select(Page).where(Page.id == page_id, Page.account == p.account))
        if page is None or not _visible(p, page.profile):
            raise HTTPException(404, "page not found")
        q = (
            select(H.version, H.change, H.previous_current, H.fact_changed_at, H.run_id, H.card_id, H.created_at)
            .where(H.page_id == page_id)
            .order_by(H.version.desc())
        )
        if version is not None:
            q = q.where(H.version == version)
        return {"page": to_dict(page), "history": [dict(r) for r in s.execute(q).mappings()]}


@router.post("/pages/{page_id:int}/{action}")
def pin_page(page_id: int, action: str, p: Principal = Depends(admin)):
    """고정(pin)·고정 풀기(unpin). 고정된 페이지는 드림과 카드 자동 반영이 건드리지 않는다."""
    if action not in ("pin", "unpin"):
        raise HTTPException(404)
    with A().db.tx() as s:
        pid = s.scalar(update(Page).where(Page.id == page_id, Page.account == p.account).values(pinned=action == "pin").returning(Page.id))
        if pid is not None and action == "unpin":
            marks.reread_after_unpin(s, pid)
    if pid is None:
        raise HTTPException(404, "page not found")
    return {"id": pid, "pinned": action == "pin"}


@router.get("/pages/{type}/{slug}")
def get_page(type: str, slug: str, profile: str | None = None, repo: str | None = None, p: Principal = Depends(principal)):
    prof = resolve(p, profile, repo)
    with A().db.tx() as s:
        page = s.scalar(
            select(Page)
            .where(Page.account == p.account, Page.type == type, Page.slug == slug, _scope(p, prof))
            .order_by(Page.profile.asc().nulls_last())
            .limit(1)
        )
        if page is None:
            raise HTTPException(404, "page not found")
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


# ── 1계층 브리프 ──


@router.get("/brief")
def brief(agent: str | None = None, p: Principal = Depends(principal)):
    """에이전트가 세션 시작 때 받는 브리프: 공용 + 자기 칸. agent를 안 주면 키·토큰의 에이전트.

    토큰의 에이전트가 받아 가면 그 이름으로 칸이 생긴다 (memory는 토큰 목록을 모른다). 이름 없는 토큰이 본문 있는 칸을 받아 가면
    그 칸도 받아 간 것으로 적어, 드림이 계속 고친다."""
    who = (agent or p.agent or "").strip() or None
    if not p.inject_briefs:
        return {"shared": "", "agent": who, "agent_body": "", "agent_version": 0}
    with A().db.tx() as s:
        out = briefs.for_agent(s, p.account, who)
        # 이름 없는 토큰이 agent로 밝힌 이름은 본문이 있는 칸만 적는다 (읽기만 해도 빈 칸이 늘지 않게).
        # 이름 있는 토큰이 남의 칸을 읽은 것은 그 칸 주인이 받아 간 것이 아니다
        briefs.seen(s, p.account, p.agent or (who if out["agent_body"] else None))
        return out


@router.get("/briefs")
def list_briefs(p: Principal = Depends(principal)):
    """브리프 화면: 공용 + 에이전트 칸 전부 (없는 칸은 빈 본문, 0판). 브리프 받기가 꺼진 키에는 본문을 비워 준다.

    limit: 칸마다 쓸 수 있는 글자 수. 맨 위의 limit은 칸마다의 값을 모르는 옛 화면을 위해 남긴다.
    edited_by: 마지막 판을 누가 썼나 ('person' · 'dream' · 에이전트 이름, 아직 없으면 null)."""
    with A().db.tx() as s:
        shared_limit = PROFILE_LIMIT if profile_store.started(s, p.account) else BRIEF_LIMIT
        have = briefs.latest(s, p.account) if p.inject_briefs else {}
        names = [SHARED, *briefs.agents(s, p.account, have)]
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
    return {"limit": BRIEF_LIMIT, "scopes": out}


def write_brief(p: Principal, scope: str, body: str, base_version: int | None = None) -> dict:
    """칸 하나를 고친다. 에이전트 토큰은 자기 칸만, 사람(관리자 세션)은 모든 칸 (briefs.can_write)."""
    try:
        briefs.can_write(scope, agent=p.agent, admin=p.admin)
    except briefs.BriefDenied as e:
        raise HTTPException(403, str(e)) from e
    with A().db.tx() as s:
        cid = briefs.edit_card(s, p.account, scope, body, agent=p.agent, base_version=base_version)
    applied = False
    try:
        out = cards.decide(A(), p.account, cid, True)
        applied = out["status"] == "applied"
        return out
    except cards.CardError as e:
        raise HTTPException(422, str(e)) from e
    finally:
        if not applied:
            with A().db.tx() as s:
                cards.discard(s, cid)


@router.put("/brief")
def put_brief(b: BriefIn, p: Principal = Depends(principal)):
    """직접 고치기 (카드 없이 바로 반영). 사람은 모든 칸, 에이전트는 자기 칸만. 한 칸 6,000자, 나 프로필이 시작된 shared는 3,000자.

    나 프로필은 줄로 다시 적는다. 다 들어가지 않으면 쓰지 않고 422로 몇 자 넘는지 알린다.
    base_version을 주면 그사이 다른 쪽이 고치거나 가렸을 때 덮어쓰지 않고 stale을 돌려준다."""
    return write_brief(p, b.scope, b.body, b.base_version)


# ── 승인 카드 ──


@router.get("/cards")
def list_cards(status: str = "pending", p: Principal = Depends(admin)):
    with A().db.tx() as s:
        cards_ = s.scalars(select(Card).where(Card.account == p.account, Card.status == status).order_by(Card.created_at.desc()))
        return {"cards": [to_dict(c) for c in cards_]}


@router.post("/cards/{card_id}/{decision}")
def decide_card(card_id: str, decision: str, p: Principal = Depends(admin)):
    if decision not in ("approve", "reject"):
        raise HTTPException(404)
    try:
        return cards.decide(A(), p.account, card_id, decision == "approve")
    except cards.CardError as e:
        raise HTTPException(409, str(e)) from e
