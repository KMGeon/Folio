"""Accounts: who may sign in, role changes (the old change_account_role / bootstrap_master functions)."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from folio_server.accounts import repo
from folio_server.accounts.repo import AccountRow, account_row
from folio_server.auth import repo as auth_repo
from folio_server.auth import throttle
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
    3. else a new account, if the email is allowed: the master when the server has none, otherwise a member.

    The Google photo address is written on every sign-in, so a changed photo shows up at the next one.
    """
    async with db.tx() as s:
        found = await repo.by_google_sub(s, sub)
        if found is not None:
            if found.disabled_at is not None:
                raise NotAllowed()
            if email and found.email != email:
                found.email = email
            found.picture_url = picture
            return account_row(found)
        if email.lower() not in allowed:
            raise NotAllowed()
        unlinked = await repo.unlinked_by_email(s, email)
        if unlinked is not None:
            if unlinked.disabled_at is not None:
                raise NotAllowed()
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
                # The first allowed person on a server without a master owns it. Two at once: the single-master
                # index refuses one, which comes back round as a member.
                role = "member" if await repo.master(s) else "master"
                made = await repo.create(s, handle=handle, email=email, google_sub=sub, role=role, picture_url=picture)
                return account_row(made)
        except StoreConflict:
            # Someone took the handle (or the same sub signed in twice at once): look again.
            async with db.tx() as s:
                found = await repo.by_google_sub(s, sub)
                if found is not None:
                    return account_row(found)
    raise NotAllowed()


# ---------- accounts with a password ----------


async def any_account(db: Database) -> bool:
    async with db.tx() as s:
        return await repo.count(s) > 0


async def create_first(db: Database, handle: str, password_hash: str) -> AccountRow | None:
    """The master of a fresh server; None when any account exists (two at once: the table lock lets one through)."""
    async with db.tx() as s:
        await repo.lock(s)
        if await repo.count(s):
            return None
        return account_row(await repo.create(s, handle=handle, role="master", password_hash=password_hash))


async def create_with_password(db: Database, handle: str, password_hash: str, role: str) -> AccountRow | None:
    """None when the name is taken."""
    async with db.tx() as s:
        await repo.lock(s)
        if await repo.handle_taken(s, handle):
            return None
        return account_row(await repo.create(s, handle=handle, role=role, password_hash=password_hash))


async def password_of(db: Database, handle: str) -> tuple[str | None, str | None]:
    """(account id, hash) of an account that may sign in with a password, else (None, None)."""
    async with db.tx() as s:
        a = await repo.by_handle(s, handle)
        if a is None or a.disabled_at is not None or a.password_hash is None:
            return None, None
        return str(a.id), a.password_hash


async def rehash(db: Database, account_id: str, old: str, new: str) -> None:
    """The same password under newer settings. Left alone if the password changed meanwhile."""
    async with db.tx() as s:
        a = await repo.by_id(s, account_id)
        if a is not None and a.password_hash == old:
            a.password_hash = new


async def set_password(db: Database, account_id: str, password_hash: str, keep_session: str | None = None) -> None:
    async with db.tx() as s:
        a = await repo.by_id(s, account_id)
        if a is None:
            raise LookupError("계정이 없습니다")
        a.password_hash = password_hash
        await auth_repo.delete_sessions_of(s, a.id, keep_session)


async def reset_password(db: Database, target: str, password_hash: str) -> AccountRow | None:
    """The master gives another account a new password. Never the master's own (that one needs the current password)."""
    async with db.tx() as s:
        a = await repo.by_id(s, target)
        if a is None or a.role == "master":
            return None
        a.password_hash = password_hash
        await auth_repo.delete_sessions_of(s, a.id)
        await throttle.clear(s, [throttle.per_user(a.handle)])
        return account_row(a)


async def sign_out(db: Database, account_id: str) -> None:
    async with db.tx() as s:
        await auth_repo.delete_sessions_of(s, uuid.UUID(account_id))


async def set_email(db: Database, handle: str, email: str) -> AccountRow | None:
    """Operator action (`folio-server set-email`): the Google identity with this email takes over the account
    at its next sign-in (`for_google`, step 2). None when there is no such account, it already has a Google
    identity, or another account carries the email."""
    async with db.tx() as s:
        await repo.lock(s)
        a = await repo.by_handle(s, handle)
        other = await repo.by_email(s, email)
        if a is None or a.google_sub is not None or (other is not None and other.id != a.id):
            return None
        a.email = email
        return account_row(a)


async def set_disabled(db: Database, target: str, disabled: bool) -> AccountRow | None:
    """Stops or restores an account (sign-in and tokens). Its memories stay. Never the master."""
    async with db.tx() as s:
        a = await repo.by_id(s, target)
        if a is None or a.role == "master":
            return None
        a.disabled_at = datetime.now(UTC) if disabled else None
        if disabled:
            await auth_repo.delete_sessions_of(s, a.id)
        return account_row(a)


async def recover(db: Database, handle: str, password_hash: str) -> AccountRow | None:
    """Operator action (`folio-server reset-password HANDLE`): any account, the master too, and its wait is lifted."""
    async with db.tx() as s:
        a = await repo.by_handle(s, handle)
        if a is None:
            return None
        a.password_hash = password_hash
        await auth_repo.delete_sessions_of(s, a.id)
        await throttle.clear_all(s)  # the operator is at the server: whoever was waiting may try again
        return account_row(a)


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
