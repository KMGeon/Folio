"""2계층 페이지 읽기 (쓰기는 드림과 카드만, 사람은 고정만), 1계층 브리프, 카드."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, insert, literal, or_, select, update
from sqlalchemy.dialects.postgresql import distinct_on

from folio_memory_server.admin.auth import Principal
from folio_memory_server.db.models import Brief, Card, Episode, EpisodeMark, Page, PageHistory, to_dict
from folio_memory_server.pages import cards
from folio_memory_server.pages.schemas import BriefIn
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
def brief(p: Principal = Depends(principal)):
    if not p.inject_briefs:
        return {"USER": "", "MEMORY": ""}
    with A().db.tx() as s:
        rows = s.execute(
            select(Brief.kind, Brief.body)
            .ext(distinct_on(Brief.kind))
            .where(Brief.account == p.account)
            .order_by(Brief.kind, Brief.version.desc())
        ).all()
    out = {"USER": "", "MEMORY": ""}
    out.update({kind: body for kind, body in rows})
    return out


@router.put("/brief")
def put_brief(b: BriefIn, p: Principal = Depends(admin)):
    """사람이 직접 고치는 경로 (카드 없이). 합계 4,000자 제한은 카드와 같다."""
    with A().db.tx() as s:
        cid = s.scalar(
            insert(Card)
            .values(
                account=p.account,
                profile="personal",
                kind="brief_edit",
                title=f"{b.kind} 직접 수정",
                reason="manual",
                payload={"kind": b.kind, "body": b.body},
            )
            .returning(Card.id)
        )
    try:
        return cards.decide(A(), p.account, str(cid), True)
    except cards.CardError as e:
        raise HTTPException(422, str(e)) from e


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
