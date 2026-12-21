"""1계층 브리프: 칸(scope)마다 마지막 판. 'shared'는 모든 에이전트, 나머지는 그 에이전트만 받는다."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Brief, Key
from folio_memory_server.pages.schemas import DEFAULT_AGENTS, SHARED

LEGACY = ("USER", "MEMORY")  # 0004 전 칸. 기록으로만 남고 내보내지 않는다


def latest(s: Session, account: str) -> dict[str, Brief]:
    """칸 → 마지막 판 (예전 USER·MEMORY는 뺀다)."""
    rows = s.scalars(
        select(Brief)
        .ext(distinct_on(Brief.scope))
        .where(Brief.account == account, Brief.scope.not_in(LEGACY))
        .order_by(Brief.scope, Brief.version.desc())
    ).all()
    return {b.scope: b for b in rows}


def agents(s: Session, account: str, have: dict[str, Brief]) -> list[str]:
    """화면에 보일 에이전트 칸: 기본 + 키에 적힌 에이전트 + 이미 쓴 칸."""
    from_keys = s.scalars(select(Key.agent).distinct().where(Key.account == account, Key.agent.is_not(None))).all()
    names = set(DEFAULT_AGENTS) | {a for a in from_keys if a} | (set(have) - {SHARED})
    return sorted(names)


def for_agent(s: Session, account: str, agent: str | None) -> dict:
    """에이전트 하나가 받을 브리프: 공용 + 그 에이전트 칸."""
    have = latest(s, account)
    shared = have.get(SHARED)
    own = have.get(agent) if agent and agent != SHARED else None
    return {"shared": shared.body if shared else "", "agent": agent, "agent_body": own.body if own else ""}
