"""What other features may ask the auth feature."""

from __future__ import annotations

import uuid

from folio_server.auth import repo
from folio_server.auth.repo import TokenInfo
from folio_server.db.engine import Database


async def agent_tokens(db: Database, account_id: str) -> list[TokenInfo]:
    """Live tokens of the account that are pinned to an agent name."""
    async with db.tx() as s:
        return await repo.agent_tokens(s, account_id)


async def token_names(db: Database, account_id: str, ids: set[str]) -> dict[str, str]:
    """Token id -> the name its owner gave it, revoked tokens too."""
    if not ids:
        return {}
    async with db.tx() as s:
        return await repo.token_names(s, account_id, [uuid.UUID(i) for i in ids])
