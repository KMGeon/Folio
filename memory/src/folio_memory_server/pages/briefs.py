"""1계층 브리프: 칸(scope)마다 마지막 판. 'shared'는 모든 에이전트, 나머지는 그 에이전트만 받는다.

공용 칸은 사람만 고친다 (드림 제안도 사람 승인). 에이전트 칸은 그 에이전트가 자기 CLAUDE.md처럼
직접 고치고, 드림 제안도 바로 반영된다. 에이전트는 다른 칸을 고치지 못한다."""

from __future__ import annotations

import re

from sqlalchemy import func, insert, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Brief, BriefAgent, Card, Key
from folio_memory_server.pages.schemas import SCOPE_PATTERN, SHARED

LEGACY = ("USER", "MEMORY")  # 0004 전 칸. 기록으로만 남고 내보내지 않는다
ACTIVE_DAYS = 30  # 이 기간 안에 브리프를 받아 간 에이전트만 칸이 보인다 (이미 쓴 칸은 늘 보인다)
AGENT_REASON = "agent:"  # 에이전트가 직접 고친 카드의 reason 머리
_SCOPE_RE = re.compile(SCOPE_PATTERN)


class BriefDenied(PermissionError):
    """이 호출자는 그 칸을 고칠 수 없다."""


def latest(s: Session, account: str) -> dict[str, Brief]:
    """칸 → 마지막 판 (예전 USER·MEMORY는 뺀다)."""
    rows = s.scalars(
        select(Brief)
        .ext(distinct_on(Brief.scope))
        .where(Brief.account == account, Brief.scope.not_in(LEGACY))
        .order_by(Brief.scope, Brief.version.desc())
    ).all()
    return {b.scope: b for b in rows}


def seen(s: Session, account: str, agent: str | None) -> None:
    """에이전트가 브리프를 받아 갔다: 칸 목록에 올린다 (한 시간에 한 번만 시각을 고친다)."""
    if not agent or agent == SHARED or not _SCOPE_RE.match(agent):
        return
    stmt = pg_insert(BriefAgent).values(account=account, agent=agent)
    s.execute(
        stmt.on_conflict_do_update(
            index_elements=[BriefAgent.account, BriefAgent.agent],
            set_={"last_seen": func.now()},
            where=BriefAgent.last_seen < func.now() - func.make_interval(0, 0, 0, 0, 1),
        )
    )


def agents(s: Session, account: str, have: dict[str, Brief]) -> list[str]:
    """에이전트 칸: 최근 브리프를 받아 간 에이전트 + (자체 운영) 키에 적힌 에이전트 + 이미 쓴 칸."""
    recent = s.scalars(
        select(BriefAgent.agent).where(
            BriefAgent.account == account, BriefAgent.last_seen > func.now() - func.make_interval(0, 0, 0, ACTIVE_DAYS)
        )
    ).all()
    from_keys = s.scalars(
        select(Key.agent).distinct().where(Key.account == account, Key.agent.is_not(None), Key.revoked_at.is_(None))
    ).all()
    names = {a for a in (*recent, *from_keys) if a and _SCOPE_RE.match(a)} | (set(have) - {SHARED})
    return sorted(names - {SHARED})


def for_agent(s: Session, account: str, agent: str | None) -> dict:
    """에이전트 하나가 받을 브리프: 공용 + 그 에이전트 칸 (판 번호는 고칠 때 base_version으로 쓴다)."""
    have = latest(s, account)
    shared = have.get(SHARED)
    own = have.get(agent) if agent and agent != SHARED else None
    return {
        "shared": shared.body if shared else "",
        "agent": agent,
        "agent_body": own.body if own else "",
        "agent_version": own.version if own else 0,
    }


def read(app, account: str, agent: str | None, *, seen_by: str | None) -> dict:
    """에이전트가 받아 가는 브리프. seen_by: 받아 간 에이전트 (토큰의 이름). 그 이름으로 칸 목록에 올린다."""
    with app.db.tx() as s:
        if seen_by:
            seen(s, account, seen_by)
        return for_agent(s, account, agent)


def overview(app, account: str, *, with_body: bool) -> list[dict]:
    """브리프 화면의 칸 전부: 공용 + 에이전트 칸 (없는 칸은 빈 본문, 0판). with_body가 아니면 본문을 비운다."""
    with app.db.tx() as s:
        have = latest(s, account) if with_body else {}
        names = [SHARED, *agents(s, account, have)]
        by = editors(s, list(have.values()))
        out = []
        for n in names:
            b = have.get(n)
            out.append(
                {
                    "scope": n,
                    "body": b.body if b else "",
                    "version": b.version if b else 0,
                    "approved_at": b.approved_at if b else None,
                    "edited_by": by.get(b.id) if b else None,
                }
            )
    return out


def can_write(scope: str, *, agent: str | None, admin: bool) -> None:
    """에이전트 토큰은 자기 칸만, 사람(에이전트 이름 없는 관리자 세션)은 모든 칸."""
    if agent:
        if scope != agent:
            raise BriefDenied(f"agent {agent} can only edit its own brief scope")
        return
    if not admin:
        raise BriefDenied("admin only")


def edit_card(app, account: str, scope: str, body: str, *, agent: str | None, base_version: int | None) -> str:
    """직접 고치기를 카드 한 장으로 남긴다 (누가 고쳤는지 기록). 반영은 cards.decide가 한다."""
    by = f"{AGENT_REASON}{agent}" if agent else "manual"
    with app.db.tx() as s:
        cid = s.scalar(
            insert(Card)
            .values(
                account=account,
                profile="personal",
                kind="brief_edit",
                title=f"{scope} 직접 수정",
                reason=by,
                payload={"scope": scope, "body": body},
                base_version=base_version,
            )
            .returning(Card.id)
        )
    return str(cid)


def editors(s: Session, briefs: list[Brief]) -> dict[int, str]:
    """판마다 누가 고쳤나: 'person' · 'dream' · 에이전트 이름."""
    ids = [b.card_id for b in briefs if b.card_id]
    cards = {c.id: c for c in s.scalars(select(Card).where(Card.id.in_(ids)))} if ids else {}
    out: dict[int, str] = {}
    for b in briefs:
        c = cards.get(b.card_id) if b.card_id else None
        if c is not None and c.run_id is not None:
            out[b.id] = "dream"
        elif c is not None and c.reason.startswith(AGENT_REASON):
            out[b.id] = c.reason[len(AGENT_REASON) :]
        else:
            out[b.id] = "person"
    return out


def agent_scope_filter():
    """드림 자동 반영에 넣을 카드: 브리프 카드 중 에이전트 칸만 (공용은 사람 몫)."""
    return or_(Card.kind != "brief_edit", Card.payload["scope"].astext != SHARED)
