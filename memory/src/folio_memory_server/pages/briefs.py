"""브리프(3층): 칸(scope)마다 마지막 판. 'shared'는 모든 에이전트, 나머지는 그 에이전트만 받는다.

공용 칸은 '나 프로필'이다: 드림이 승인 없이 고치고(profile_store.py) 사람도 직접 고친다. 에이전트 칸은 그 에이전트가
자기 CLAUDE.md처럼 직접 고치고, 드림 제안도 바로 반영된다. 에이전트는 다른 칸을 고치지 못한다."""

from __future__ import annotations

import re

from sqlalchemy import func, insert, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Brief, BriefAgent, Card, Key
from folio_memory_server.pages.schemas import SCOPE_PATTERN, SHARED
from folio_memory_server.shared.app import App

LEGACY = ("USER", "MEMORY")  # 0004 전 칸. 기록으로만 남고 내보내지 않는다
ACTIVE_DAYS = 30  # 이 기간 안에 브리프를 받아 간 에이전트의 칸만 드림에게 준다. 화면에는 이미 쓴 칸도 늘 보인다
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


def lock(s: Session, account: str, scope: str) -> None:
    """칸 하나를 쓰는 동안 잠근다. 같은 칸을 동시에 고치면 차례로 → 판 번호가 부딪치지 않는다."""
    s.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"brief:{account}:{scope}", 0))))


def current(s: Session, account: str, scope: str) -> Brief | None:
    """칸 하나의 마지막 판."""
    return s.scalar(select(Brief).where(Brief.account == account, Brief.scope == scope).order_by(Brief.version.desc()).limit(1))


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


def readers(s: Session, account: str) -> list[str]:
    """최근 브리프를 받아 간 에이전트. 드림은 이 칸만 고친다 (아무도 읽지 않는 칸에 쓰지 않게)."""
    return list(
        s.scalars(
            select(BriefAgent.agent)
            .where(BriefAgent.account == account, BriefAgent.last_seen > func.now() - func.make_interval(0, 0, 0, ACTIVE_DAYS))
            .order_by(BriefAgent.agent)
        )
    )


def agents(s: Session, account: str, have: dict[str, Brief]) -> list[str]:
    """화면에 보일 에이전트 칸: 최근 브리프를 받아 간 에이전트 + (자체 운영) 키에 적힌 에이전트 + 이미 쓴 칸."""
    from_keys = s.scalars(
        select(Key.agent).distinct().where(Key.account == account, Key.agent.is_not(None), Key.revoked_at.is_(None))
    ).all()
    names = {a for a in (*readers(s, account), *from_keys) if a and _SCOPE_RE.match(a)} | (set(have) - {SHARED})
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


def read(app: App, account: str, agent: str | None, *, caller: str | None) -> dict:
    """에이전트가 받아 가는 브리프. caller: 요청이 밝힌 에이전트 이름 (밝히지 않았으면 None).

    받아 간 이름을 칸 목록에 올린다. 이름을 밝히지 않은 요청이 ?agent=로 읽은 칸은 본문이 있는 칸만 적는다 (읽기만 해도 빈 칸이 늘지 않게).
    이름을 밝힌 요청이 남의 칸을 읽은 것은 그 칸 주인이 받아 간 것이 아니다."""
    with app.db.tx() as s:
        out = for_agent(s, account, agent)
        seen(s, account, caller or (agent if out["agent_body"] else None))
        return out


def can_write(scope: str, *, agent: str | None, admin: bool) -> None:
    """에이전트 이름을 밝힌 요청은 자기 칸만, 사람(이름을 밝히지 않은 관리자 세션)은 모든 칸."""
    if agent:
        if scope != agent:
            raise BriefDenied(f"agent {agent} can only edit its own brief scope")
        return
    if not admin:
        raise BriefDenied("admin only")


def edit_card(s: Session, account: str, scope: str, body: str, *, agent: str | None, base_version: int | None) -> str:
    """직접 고치기를 카드 한 장으로 남긴다 (누가 고쳤는지 기록). 반영은 cards.decide가 한다."""
    by = f"{AGENT_REASON}{agent}" if agent else "manual"
    return str(
        s.scalar(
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
    )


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
    """드림 자동 반영에 넣을 카드: 공용 칸 카드는 뺀다. 드림은 더 만들지 않고, 예전에 쌓인 것은 사람이 정한다."""
    return or_(Card.kind != "brief_edit", Card.payload["scope"].astext != SHARED)
