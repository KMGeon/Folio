"""Slows down password guessing. Counts live in the database, so every copy of the server shares them.

An attempt is counted before the password is checked: guesses sent at the same moment cannot slip past the limit.
"""

from __future__ import annotations

import hashlib
import math
from datetime import datetime, timedelta

from sqlalchemy import case, delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from folio_server.db.models import LoginAttempt

FREE = 10  # attempts before the first wait
FIRST_WAIT = timedelta(seconds=30)
MAX_WAIT = timedelta(minutes=15)
FORGET_AFTER = timedelta(days=1)


def user_key(handle: str) -> str:
    return _key(f"user:{handle}")


def ip_key(ip: str | None) -> str:
    return _key(f"ip:{ip or 'unknown'}")


def _key(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def attempt(s: AsyncSession, keys: list[str], now: datetime) -> int | None:
    """Counts one attempt on every key. Seconds to wait when one of them is blocked, else None."""
    for key in keys:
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
        if failures >= FREE:
            wait = min(FIRST_WAIT * 2 ** min(failures - FREE, 10), MAX_WAIT)
            await s.execute(update(LoginAttempt).where(LoginAttempt.key == key).values(blocked_until=now + wait))
    return None


async def clear(s: AsyncSession, keys: list[str]) -> None:
    await s.execute(delete(LoginAttempt).where(LoginAttempt.key.in_(keys)))


async def delete_old(s: AsyncSession, now: datetime) -> None:
    await s.execute(delete(LoginAttempt).where(LoginAttempt.last_at < now - FORGET_AFTER))
