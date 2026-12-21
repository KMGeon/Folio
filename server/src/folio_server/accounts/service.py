"""Accounts: who may sign in, role changes (the old change_account_role / bootstrap_master functions)."""

from __future__ import annotations

import re
import uuid

from folio_server.accounts import repo
from folio_server.accounts.repo import AccountRow, account_row
from folio_server.db.engine import Database
from folio_server.shared.errors import StoreConflict

_HANDLE_BAD = re.compile(r"[^a-z0-9]")


class NotAllowed(Exception):
    """The Google identity has no account and may not get one."""


def handle_from_email(email: str) -> str:
    base = _HANDLE_BAD.sub("", email.split("@", 1)[0].lower())[:28]
    return base if len(base) >= 2 else f"user{base}"


async def list_accounts(db: Database) -> list[AccountRow]:
    async with db.tx() as s:
        return [account_row(a) for a in await repo.list_all(s)]


async def change_role(db: Database, actor: str, target: str, role: str) -> AccountRow | None:
    """Only the master may change roles, only to admin or member, never the master's own row."""
    if role not in ("admin", "member"):
        return None
    async with db.tx() as s:
        await repo.lock(s)
        me = await repo.by_id(s, actor)
        if me is None or me.role != "master":
            return None
        changed = await repo.set_role(s, uuid.UUID(target), role)
        return account_row(changed) if changed else None


async def for_google(db: Database, *, sub: str, email: str, allowed: frozenset[str], picture: str | None = None) -> AccountRow:
    """The account of a verified Google identity.

    1. the account already linked to this `sub`;
    2. else an account imported with this email and no Google link yet (allowed emails only);
    3. else a new member account, if the email is allowed.

    The Google photo address is written on every sign-in, so a changed photo shows up at the next one.
    """
    async with db.tx() as s:
        found = await repo.by_google_sub(s, sub)
        if found is not None:
            if email and found.email != email:
                found.email = email
            found.picture_url = picture
            return account_row(found)
        if email.lower() not in allowed:
            raise NotAllowed()
        unlinked = await repo.unlinked_by_email(s, email)
        if unlinked is not None:
            unlinked.google_sub = sub
            unlinked.picture_url = picture
            return account_row(unlinked)
    base = handle_from_email(email)
    for n in range(50):
        handle = base if n == 0 else f"{base[:28]}{n + 1}"
        try:
            async with db.tx() as s:
                if await repo.handle_taken(s, handle):
                    continue
                return account_row(await repo.create(s, handle=handle, email=email, google_sub=sub, picture_url=picture))
        except StoreConflict:
            # Someone took the handle (or the same sub signed in twice at once): look again.
            async with db.tx() as s:
                found = await repo.by_google_sub(s, sub)
                if found is not None:
                    return account_row(found)
    raise NotAllowed()


async def bootstrap_master(db: Database, email: str) -> AccountRow:
    """Operator action (python -m folio_server.accounts.bootstrap EMAIL): make that account the master."""
    async with db.tx() as s:
        await repo.lock(s)
        target = await repo.by_email(s, email)
        if target is None:
            raise LookupError("이 이메일의 계정이 없습니다. 먼저 Google로 로그인해 주세요")
        current = await repo.master(s)
        if current is not None and current.id != target.id:
            raise LookupError("다른 마스터가 이미 있습니다")
        target.role = "master"
        return account_row(target)
