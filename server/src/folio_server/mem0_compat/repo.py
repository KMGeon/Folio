"""SQL for app.mem0_events and app.mem0_compat_calls."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from folio_server.db.models import Mem0CompatCall, Mem0Event


async def add_event(s: AsyncSession, account_id: str, token_id: str | None, result: dict) -> Mem0Event:
    event = Mem0Event(account_id=uuid.UUID(account_id), token_id=uuid.UUID(token_id) if token_id else None, result=result)
    s.add(event)
    await s.flush()
    await s.refresh(event)
    return event


async def get_event(s: AsyncSession, account_id: str, event_id: uuid.UUID) -> Mem0Event | None:
    return await s.scalar(select(Mem0Event).where(Mem0Event.id == event_id, Mem0Event.account_id == uuid.UUID(account_id)))


async def count_call(s: AsyncSession, day: date, route: str, agent: str, at: datetime) -> None:
    stmt = pg_insert(Mem0CompatCall).values(day=day, route=route, agent=agent, calls=1, last_at=at)
    await s.execute(
        stmt.on_conflict_do_update(
            index_elements=[Mem0CompatCall.day, Mem0CompatCall.route, Mem0CompatCall.agent],
            set_={"calls": Mem0CompatCall.calls + 1, "last_at": stmt.excluded.last_at},
        )
    )
