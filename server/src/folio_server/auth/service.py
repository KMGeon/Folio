"""What other features may ask the auth feature."""

from __future__ import annotations

from folio_server.auth import repo
from folio_server.auth.repo import TokenInfo
from folio_server.db.engine import Database


async def agent_tokens(db: Database, account_id: str) -> list[TokenInfo]:
    """Live tokens of the account that carry an agent name."""
    async with db.tx() as s:
        return await repo.agent_tokens(s, account_id)
