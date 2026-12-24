"""Slows down password guessing. Counts live in the database, so every copy of the server shares them.

An attempt is counted before the password is checked: guesses sent at the same moment cannot slip past the limit.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import case, delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from folio_server.db.models import LoginAttempt

# Attempts before the first wait. An address is held back early. An account only after many more, from
# everywhere together: a tight limit there would let any stranger keep its owner out.
FREE_PER_IP = 10
FREE_PER_USER = 100
FIRST_WAIT = timedelta(seconds=30)
MAX_WAIT = timedelta(minutes=15)
FORGET_AFTER = timedelta(days=1)


@dataclass(frozen=True)
class Limit:
    key: str
    free: int


def per_user(handle: str) -> Limit:
    return Limit(_key(f"user:{handle}"), FREE_PER_USER)


def per_ip(ip: str | None) -> Limit:
    return Limit(_key(f"ip:{ip or 'unknown'}"), FREE_PER_IP)


def _key(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def attempt(s: AsyncSession, limits: list[Limit], now: datetime) -> int | None:
    """Counts one attempt on each limit in turn and stops at a blocked one: seconds to wait, else None.
    Put the address first, so one that is already blocked no longer counts against anybody's account."""
    for limit in limits:
        key = limit.key
        failures = await s.scalar(
            insert(LoginAttempt)
            .values(key=key, failures=1, last_at=now)
            .on_conflict_do_update(
                index_elements=[LoginAttempt.key],
                set_={"failures": case((LoginAttempt.last_at < now - FORGET_AFTER, 1), else_=LoginAttempt.failures + 1), "last_at": now},
                where=or_(LoginAttempt.blocked_until.is_(None), LoginAttempt.blocked_until <= now),
            )
            .returning(LoginAttempt.failures)
        )
        if failures is None:
            until = await s.scalar(select(LoginAttempt.blocked_until).where(LoginAttempt.key == key))
            return max(1, math.ceil((until - now).total_seconds())) if until else 1
        if failures >= limit.free:
            wait = min(FIRST_WAIT * 2 ** min(failures - limit.free, 10), MAX_WAIT)
            await s.execute(update(LoginAttempt).where(LoginAttempt.key == key).values(blocked_until=now + wait))
    return None


async def clear(s: AsyncSession, limits: list[Limit]) -> None:
    await s.execute(delete(LoginAttempt).where(LoginAttempt.key.in_([x.key for x in limits])))


async def clear_all(s: AsyncSession) -> None:
    await s.execute(delete(LoginAttempt))


async def delete_old(s: AsyncSession, now: datetime) -> None:
    await s.execute(delete(LoginAttempt).where(LoginAttempt.last_at < now - FORGET_AFTER))
