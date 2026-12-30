"""SQL for app.api_tokens, app.login_sessions and app.login_states."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from folio_server.db.models import Account, ApiToken, LoginSession, LoginState
from folio_server.shared.rows import plain

from .tokens import DEFAULT_SCOPES, normalize_scopes


@dataclass(frozen=True)
class TokenRow:
    id: str
    revoked_at: str | None
    account_id: str
    handle: str
    role: str
    memory_account: str
    email: str | None = None
    scopes: tuple[str, ...] = DEFAULT_SCOPES
    agent: str | None = None
    profile: str | None = None
    reads_shared: bool = True
    inject_briefs: bool = True


@dataclass(frozen=True)
class TokenInfo:
    id: str
    name: str
    agent: str | None
    prefix: str
    created_at: str
    last_used_at: str | None
    scopes: tuple[str, ...] = DEFAULT_SCOPES
    profile: str | None = None
    reads_shared: bool = True
    inject_briefs: bool = True


@dataclass(frozen=True)
class SessionRow:
    account_id: str
    handle: str
    role: str
    email: str | None
    memory_account: str
    expires_at: datetime
    last_seen_at: datetime
    picture_url: str | None = None


def _info(t: ApiToken) -> TokenInfo:
    return TokenInfo(
        id=str(t.id),
        name=t.name,
        agent=t.agent,
        prefix=t.prefix,
        created_at=plain(t.created_at),
        last_used_at=plain(t.last_used_at),
        scopes=normalize_scopes(t.scopes),
        profile=t.profile,
        reads_shared=t.reads_shared,
        inject_briefs=t.inject_briefs,
    )


# ---------- tokens ----------


async def find_token(s: AsyncSession, token_hash: str) -> TokenRow | None:
    row = (
        await s.execute(
            select(ApiToken, Account)
            .join(Account, Account.id == ApiToken.account_id)
            .where(ApiToken.token_hash == token_hash, Account.disabled_at.is_(None))
        )
    ).first()
    if row is None:
        return None
    t, a = row
    return TokenRow(
        id=str(t.id),
        revoked_at=plain(t.revoked_at),
        account_id=str(a.id),
        handle=a.handle,
        role=a.role,
        memory_account=a.memory_account,
        email=a.email,
        scopes=normalize_scopes(t.scopes),
        agent=(t.agent or "").strip() or None,
        profile=t.profile,
        reads_shared=t.reads_shared,
        inject_briefs=t.inject_briefs,
    )


async def list_tokens(s: AsyncSession, account_id: str) -> list[TokenInfo]:
    rows = await s.scalars(
        select(ApiToken)
        .where(ApiToken.account_id == uuid.UUID(account_id), ApiToken.revoked_at.is_(None))
        .order_by(ApiToken.created_at.desc(), ApiToken.id)
    )
    return [_info(t) for t in rows]


async def create_token(
    s: AsyncSession,
    account_id: str,
    *,
    name: str,
    agent: str | None,
    prefix: str,
    token_hash: str,
    scopes: tuple[str, ...],
    profile: str | None,
    reads_shared: bool,
    inject_briefs: bool,
) -> TokenInfo:
    t = await s.scalar(
        insert(ApiToken)
        .values(
            account_id=uuid.UUID(account_id),
            name=name,
            agent=agent,
            prefix=prefix,
            token_hash=token_hash,
            scopes=list(scopes),
            profile=profile,
            reads_shared=reads_shared,
            inject_briefs=inject_briefs,
        )
        .returning(ApiToken)
    )
    assert t is not None
    return _info(t)


async def revoke_token(s: AsyncSession, account_id: str, token_id: uuid.UUID) -> str | None:
    return await s.scalar(
        update(ApiToken)
        .where(ApiToken.id == token_id, ApiToken.account_id == uuid.UUID(account_id), ApiToken.revoked_at.is_(None))
        .values(revoked_at=func.now())
        .returning(ApiToken.token_hash)
    )


async def touch_token(s: AsyncSession, token_id: str) -> None:
    await s.execute(update(ApiToken).where(ApiToken.id == uuid.UUID(token_id)).values(last_used_at=func.now()))


async def agent_tokens(s: AsyncSession, account_id: str) -> list[TokenInfo]:
    """Live tokens of the account that are pinned to an agent name."""
    rows = await s.scalars(
        select(ApiToken).where(
            ApiToken.account_id == uuid.UUID(account_id),
            ApiToken.revoked_at.is_(None),
            ApiToken.agent.is_not(None),
        )
    )
    return [_info(t) for t in rows]


async def token_names(s: AsyncSession, account_id: str, ids: list[uuid.UUID]) -> dict[str, str]:
    rows = await s.execute(select(ApiToken.id, ApiToken.name).where(ApiToken.account_id == uuid.UUID(account_id), ApiToken.id.in_(ids)))
    return {str(i): name for i, name in rows}


# ---------- browser sessions ----------


async def create_session(s: AsyncSession, account_id: str, token_hash: str, expires_at: datetime) -> None:
    s.add(LoginSession(token_hash=token_hash, account_id=uuid.UUID(account_id), expires_at=expires_at))


async def find_session(s: AsyncSession, token_hash: str, now: datetime) -> SessionRow | None:
    row = (
        await s.execute(
            select(LoginSession, Account)
            .join(Account, Account.id == LoginSession.account_id)
            .where(LoginSession.token_hash == token_hash, LoginSession.expires_at > now, Account.disabled_at.is_(None))
        )
    ).first()
    if row is None:
        return None
    ls, a = row
    return SessionRow(
        account_id=str(a.id),
        handle=a.handle,
        role=a.role,
        email=a.email,
        memory_account=a.memory_account,
        expires_at=ls.expires_at,
        last_seen_at=ls.last_seen_at,
        picture_url=a.picture_url,
    )


async def touch_session(s: AsyncSession, token_hash: str, now: datetime) -> None:
    await s.execute(update(LoginSession).where(LoginSession.token_hash == token_hash).values(last_seen_at=now))


async def delete_session(s: AsyncSession, token_hash: str) -> None:
    await s.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash))


async def delete_sessions_of(s: AsyncSession, account_id: uuid.UUID, keep: str | None = None) -> None:
    """Signs the account out everywhere, but for the session whose hash is `keep`."""
    await s.execute(delete(LoginSession).where(LoginSession.account_id == account_id, LoginSession.token_hash != (keep or "")))


async def delete_expired(s: AsyncSession, now: datetime) -> int:
    gone = await s.execute(delete(LoginSession).where(LoginSession.expires_at <= now).returning(LoginSession.token_hash))
    states = await s.execute(delete(LoginState).where(LoginState.expires_at <= now).returning(LoginState.state_hash))
    return len(gone.all()) + len(states.all())


# ---------- Google login states ----------


async def put_state(s: AsyncSession, state_hash: str, verifier: str, nonce: str, next_path: str, expires_at: datetime) -> None:
    s.add(LoginState(state_hash=state_hash, verifier=verifier, nonce=nonce, next_path=next_path, expires_at=expires_at))


async def take_state(s: AsyncSession, state_hash: str, now: datetime) -> LoginState | None:
    """The state once: it is deleted as it is read, so a callback cannot be replayed."""
    return await s.scalar(delete(LoginState).where(LoginState.state_hash == state_hash, LoginState.expires_at > now).returning(LoginState))
