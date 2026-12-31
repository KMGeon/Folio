"""페이지(2층) 읽기 (쓰기는 드림과 카드만, 사람은 고정만), 브리프(3층), 드림 기록, 카드."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from folio_memory_server.pages import briefs, cards, changes, service
from folio_memory_server.pages.schemas import BRIEF_LIMIT, BriefIn
from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import admin, principal, resolve
from folio_memory_server.shared.state import A

router = APIRouter(prefix="/api/memory")


@router.get("/pages")
def list_pages(
    profile: str | None = None,
    repo: str | None = None,
    type: str | None = None,
    status: str | None = None,
    p: Principal = Depends(principal),
):
    prof = resolve(p, profile, repo)
    return {"profile": prof, "pages": service.list_pages(A(), p.account, prof, p.reads_shared, type=type, status=status, repo=repo)}


@router.get("/pages/{page_id:int}/history")
def page_history(page_id: int, version: int | None = None, p: Principal = Depends(principal)):
    out = service.history(A(), p.account, p.profile, p.reads_shared, page_id, version)
    if out is None:
        raise HTTPException(404, "page not found")
    return out


@router.post("/pages/{page_id:int}/{action}")
def pin_page(page_id: int, action: str, p: Principal = Depends(admin)):
    """고정(pin)·고정 풀기(unpin). 고정된 페이지는 드림과 카드 자동 반영이 건드리지 않는다."""
    if action not in ("pin", "unpin"):
        raise HTTPException(404)
    pid = service.pin(A(), p.account, page_id, action == "pin")
    if pid is None:
        raise HTTPException(404, "page not found")
    return {"id": pid, "pinned": action == "pin"}


@router.get("/pages/{type}/{slug}")
def get_page(type: str, slug: str, profile: str | None = None, repo: str | None = None, p: Principal = Depends(principal)):
    prof = resolve(p, profile, repo)
    out = service.get(A(), p.account, prof, p.reads_shared, type, slug)
    if out is None:
        raise HTTPException(404, "page not found")
    return out


# ── 브리프 ──


@router.get("/brief")
def brief(agent: str | None = None, p: Principal = Depends(principal)):
    """에이전트가 세션 시작 때 받는 브리프: 공용 + 자기 칸. agent를 안 주면 요청이 밝힌 에이전트.

    이름을 밝힌 요청이 받아 가면 그 이름으로 칸이 생긴다. 이름을 밝히지 않은 요청이 본문 있는 칸을 받아 가면
    그 칸도 받아 간 것으로 적어, 드림이 계속 고친다."""
    who = (agent or p.agent or "").strip() or None
    if not p.inject_briefs:
        return {"shared": "", "agent": who, "agent_body": "", "agent_version": 0}
    return briefs.read(A(), p.account, who, caller=p.agent)


@router.get("/briefs")
def list_briefs(p: Principal = Depends(principal)):
    """브리프 화면: 공용 + 에이전트 칸 전부 (없는 칸은 빈 본문, 0판). 브리프 받기가 꺼진 키에는 본문을 비워 준다.

    limit: 칸마다 쓸 수 있는 글자 수. 맨 위의 limit은 칸마다의 값을 모르는 옛 화면을 위해 남긴다.
    edited_by: 마지막 판을 누가 썼나 ('person' · 'dream' · 에이전트 이름, 아직 없으면 null)."""
    return {"limit": BRIEF_LIMIT, "scopes": service.brief_overview(A(), p.account, with_body=p.inject_briefs)}


def write_brief(p: Principal, scope: str, body: str, base_version: int | None = None) -> dict:
    """칸 하나를 고친다. 에이전트 이름을 밝힌 요청은 자기 칸만, 사람(관리자 세션)은 모든 칸 (briefs.can_write)."""
    try:
        briefs.can_write(scope, agent=p.agent, admin=p.admin)
    except briefs.BriefDenied as e:
        raise HTTPException(403, str(e)) from e
    try:
        return service.write_brief(A(), p.account, scope, body, agent=p.agent, base_version=base_version)
    except cards.CardError as e:
        raise HTTPException(422, str(e)) from e


@router.put("/brief")
def put_brief(b: BriefIn, p: Principal = Depends(principal)):
    """직접 고치기 (카드 없이 바로 반영). 사람은 모든 칸, 에이전트는 자기 칸만. 한 칸 6,000자, 나 프로필이 시작된 shared는 3,000자.

    나 프로필은 줄로 다시 적는다. 다 들어가지 않으면 쓰지 않고 422로 몇 자 넘는지 알린다.
    base_version을 주면 그사이 다른 쪽이 고치거나 가렸을 때 덮어쓰지 않고 stale을 돌려준다."""
    return write_brief(p, b.scope, b.body, b.base_version)


# ── 드림 기록 (읽기만, 관리자) ──


@router.get("/dream")
def dream_overview(p: Principal = Depends(admin)):
    """드림 화면 위의 숫자: 오늘 고친 페이지·큰 변경·브리프, 못 넣은 노트."""
    return changes.overview(A(), p.account)


@router.get("/dream/pages")
def dream_pages(before: date | None = None, p: Principal = Depends(admin)):
    """드림이 고친 페이지를 날짜별로. 더 앞의 날은 응답의 next_before를 before로 준다 (다음 둘도 같다)."""
    return changes.pages(A(), p.account, before)


@router.get("/dream/pages/{page_id:int}")
def dream_page_edits(page_id: int, day: date, p: Principal = Depends(admin)):
    """페이지 하나를 그날 고친 것들: 바뀐 줄과 근거 노트."""
    out = changes.page_edits(A(), p.account, page_id, day)
    if out is None:
        raise HTTPException(404, "page not found")
    return out


@router.get("/dream/cards")
def dream_cards(before: date | None = None, p: Principal = Depends(admin)):
    """반영한 큰 변경: 합치기·나누기·이름 바꾸기·공용으로 올리기. 승인을 기다리는 카드는 /cards에 있다."""
    return changes.cards(A(), p.account, before)


@router.get("/dream/briefs")
def dream_briefs(before: date | None = None, p: Principal = Depends(admin)):
    """드림이 고친 브리프. 사람이나 에이전트가 직접 고친 것은 없다."""
    return changes.briefs(A(), p.account, before)


@router.get("/dream/held")
def dream_held(before_id: int | None = None, limit: int = Query(50, ge=1, le=200), p: Principal = Depends(admin)):
    """드림이 페이지에 넣지 못한 노트와 까닭, 다시 읽는 때."""
    return changes.held(A(), p.account, before_id, limit)


# ── 승인 카드 ──


@router.get("/cards")
def list_cards(status: str = "pending", p: Principal = Depends(admin)):
    return {"cards": cards.list_cards(A(), p.account, status)}


@router.post("/cards/{card_id}/{decision}")
def decide_card(card_id: str, decision: str, p: Principal = Depends(admin)):
    if decision not in ("approve", "reject"):
        raise HTTPException(404)
    try:
        return cards.decide(A(), p.account, card_id, decision == "approve")
    except cards.CardError as e:
        raise HTTPException(409, str(e)) from e
