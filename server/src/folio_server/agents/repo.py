"""SQL for app.agents."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from folio_server.agents.tools import NOT_A_PROGRAM
from folio_server.db.models import Agent
from folio_server.shared.rows import plain


@dataclass(frozen=True)
class AgentRow:
    name: str
    tool: str | None
    last_seen_at: str | None
    last_token_id: str | None
    retired: bool


def _row(a: Agent) -> AgentRow:
    return AgentRow(
        name=a.name,
        tool=a.tool,
        last_seen_at=plain(a.last_seen_at),
        last_token_id=plain(a.last_token_id),
        retired=a.retired_at is not None,
    )


def _is(account_id: str, name: str):
    return (Agent.account_id == uuid.UUID(account_id), Agent.name == name)


async def find(s: AsyncSession, account_id: str, name: str) -> AgentRow | None:
    a = await s.scalar(select(Agent).where(*_is(account_id, name)))
    return _row(a) if a else None


async def list_agents(s: AsyncSession, account_id: str) -> list[AgentRow]:
    rows = await s.scalars(select(Agent).where(Agent.account_id == uuid.UUID(account_id)))
    return [_row(a) for a in rows]


async def add(s: AsyncSession, account_id: str, name: str) -> bool:
    """True when this call made the row. A row someone else is adding right now is waited for, not an error."""
    stmt = pg_insert(Agent).values(account_id=uuid.UUID(account_id), name=name).on_conflict_do_nothing().returning(Agent.name)
    return await s.scalar(stmt) is not None


async def lock_new_names(s: AsyncSession, account_id: str) -> None:
    """One at a time per account until the transaction ends, so counting and adding cannot interleave."""
    await s.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"agents:{account_id}", 0))))


async def count(s: AsyncSession, account_id: str) -> int:
    return int(await s.scalar(select(func.count()).select_from(Agent).where(Agent.account_id == uuid.UUID(account_id))) or 0)


async def set_retired(s: AsyncSession, account_id: str, name: str, retired: bool) -> bool:
    """False when there is no such agent. Retiring again keeps the first time."""
    value = func.coalesce(Agent.retired_at, func.now()) if retired else None
    return await s.scalar(update(Agent).where(*_is(account_id, name)).values(retired_at=value).returning(Agent.name)) is not None


async def touch(s: AsyncSession, account_id: str, name: str, token_id: str | None, tool: str | None) -> None:
    """`tool` stays as it was when the request does not say which program it came from and the row already knows."""
    values: dict = {"last_seen_at": func.now(), "last_token_id": uuid.UUID(token_id) if token_id else None}
    if tool in NOT_A_PROGRAM:
        values["tool"] = case((or_(Agent.tool.is_(None), Agent.tool.in_(NOT_A_PROGRAM)), tool), else_=Agent.tool)
    elif tool is not None:
        values["tool"] = tool
    await s.execute(update(Agent).where(*_is(account_id, name)).values(**values))
