"""SQL for app.accounts."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from folio_server.db.models import Account


@dataclass(frozen=True)
class AccountRow:
    id: str
    handle: str
    role: str
    email: str | None = None
    memory_account: str = ""


def account_row(a: Account) -> AccountRow:
    return AccountRow(id=str(a.id), handle=a.handle, role=a.role, email=a.email, memory_account=a.memory_account)


async def list_all(s: AsyncSession) -> list[Account]:
    return list((await s.scalars(select(Account).order_by(Account.created_at))).all())


async def by_id(s: AsyncSession, account_id: str) -> Account | None:
    return await s.get(Account, uuid.UUID(account_id))


async def by_google_sub(s: AsyncSession, sub: str) -> Account | None:
    return await s.scalar(select(Account).where(Account.google_sub == sub))


async def unlinked_by_email(s: AsyncSession, email: str) -> Account | None:
    """An account with this email that no Google identity has claimed yet."""
    return await s.scalar(
        select(Account)
        .where(func.lower(Account.email) == email.lower(), Account.google_sub.is_(None))
        .order_by(Account.created_at)
        .limit(1)
    )


async def by_email(s: AsyncSession, email: str) -> Account | None:
    return await s.scalar(select(Account).where(func.lower(Account.email) == email.lower()).order_by(Account.created_at).limit(1))


async def handle_taken(s: AsyncSession, handle: str) -> bool:
    return (await s.scalar(select(func.count()).select_from(Account).where(Account.handle == handle)) or 0) > 0


async def create(
    s: AsyncSession, *, handle: str, email: str, google_sub: str, role: str = "member", picture_url: str | None = None
) -> Account:
    account = Account(handle=handle, email=email, google_sub=google_sub, role=role, memory_account=handle, picture_url=picture_url)
    s.add(account)
    await s.flush()
    return account


async def lock(s: AsyncSession) -> None:
    """Role changes serialize on the table, as the old change_account_role function did."""
    await s.execute(text("lock table app.accounts in share row exclusive mode"))


async def set_role(s: AsyncSession, target: uuid.UUID, role: str) -> Account | None:
    return await s.scalar(update(Account).where(Account.id == target, Account.role != "master").values(role=role).returning(Account))


async def master(s: AsyncSession) -> Account | None:
    return await s.scalar(select(Account).where(Account.role == "master"))
