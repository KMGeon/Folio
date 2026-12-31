"""Which agent a request is, and the account's agents (app.agents).

A token signs the account in; the agent is the name the request says (`X-Agent-Id`), or the one
name its token is pinned to. auth/deps.py asks `resolve` for every request that carries a memory token.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from folio_server.agents import repo
from folio_server.agents.names import BAD_NAME, ME, is_agent_name, is_shaped, retired_text
from folio_server.agents.repo import AgentRow
from folio_server.db.engine import Database

logger = logging.getLogger(__name__)

TWO_NAMES = "머리글 X-Agent-Id가 서로 다른 값으로 여러 번 왔습니다. 에이전트 이름은 하나만 보내 주세요"
MAX_AGENTS = 500  # names an account's requests may add by saying them
KNOWN_TTL = 30.0  # how late another process may notice an agent was retired
TOUCH_INTERVAL = 60.0


class AgentRefused(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class AgentRetired(Exception):
    """The name is there, but its owner switched it off."""


async def list_agents(db: Database, account_id: str) -> list[AgentRow]:
    async with db.tx() as s:
        return await repo.list_agents(s, account_id)


async def pin(s: AsyncSession, account_id: str, name: str) -> None:
    """Puts the name a new token is pinned to in the table, within the token's own transaction."""
    await repo.add(s, account_id, name)
    found = await repo.find(s, account_id, name)
    if found is not None and found.retired:
        raise AgentRetired(name)


class Agents:
    def __init__(self, db: Database, clock: Callable[[], float] = time.monotonic):
        self._db = db
        self._clock = clock
        self._known: dict[tuple[str, str], tuple[bool, float]] = {}  # (account, name) -> (retired, when read)
        self._changes = 0  # a read that began before a change must not be remembered after it
        self._last_touch: dict[tuple[str, str], float] = {}
        self._background: set[asyncio.Task] = set()

    async def drain(self) -> None:
        """Waits for the last_seen_at writes still in flight (tests, shutdown)."""
        if self._background:
            await asyncio.gather(*self._background, return_exceptions=True)

    async def resolve(self, account_id: str, token_id: str | None, pinned: str | None, says: Sequence[str], tool: str | None) -> str | None:
        """The request's agent: the pinned name, else the name it says, else none. AgentRefused when it may not be.

        `says` is every `X-Agent-Id` the request carries: blank ones do not count, and the rest must agree.
        """
        names, tool = {n.strip() for n in says} - {""}, (tool or "").strip()
        if len(names) > 1:
            raise AgentRefused(422, TWO_NAMES)
        said = names.pop() if names else None
        if pinned and said and said != pinned:
            raise AgentRefused(
                403,
                f"이 토큰은 에이전트 '{pinned}'로 고정되어 있어 '{said}'(으)로 쓸 수 없습니다. "
                f"설정의 에이전트 이름을 '{pinned}'로 맞추거나 지워 주세요",
            )
        if pinned == ME:  # the owner's name, not an agent: it has no row and no inbox
            return pinned
        name = pinned or said
        if name is None:
            return None
        if not pinned and not is_agent_name(name):
            raise AgentRefused(422, BAD_NAME)
        if await self._retired(account_id, name, limited=not pinned):
            raise AgentRefused(403, retired_text(name))
        self._maybe_touch(account_id, name, token_id, tool if is_shaped(tool) else None)
        return name

    async def refuse_retired(self, account_id: str, name: str) -> None:
        """For a caller known by something other than a token: nothing is added or marked as seen."""
        if await self._retired(account_id, name, add=False):
            raise AgentRefused(403, retired_text(name))

    async def _retired(self, account_id: str, name: str, *, limited: bool = True, add: bool = True) -> bool:
        """Whether the agent is switched off. A name not in the table is added, unless `add` is off."""
        key, now = (account_id, name), self._clock()
        known = self._known.get(key)
        if known and now - known[1] < KNOWN_TTL:
            return known[0]
        changes = self._changes
        async with self._db.tx() as s:
            found = await repo.find(s, account_id, name)
            if found is None:
                if not add:
                    return False
                await self._add(s, account_id, name, limited)
                found = await repo.find(s, account_id, name)
        retired = found is not None and found.retired
        if changes == self._changes:
            self._sweep(now)
            self._known[key] = (retired, now)
        return retired

    async def _add(self, s: AsyncSession, account_id: str, name: str, limited: bool) -> None:
        if limited:
            await repo.lock_new_names(s, account_id)
            if await repo.find(s, account_id, name) is not None:  # added while this waited for its turn
                return
            if await repo.count(s, account_id) >= MAX_AGENTS:
                raise AgentRefused(403, f"에이전트가 {MAX_AGENTS}개를 넘었습니다. 안 쓰는 이름을 밝히고 있지 않은지 확인해 주세요")
        await repo.add(s, account_id, name)

    def _sweep(self, now: float) -> None:
        for key in [k for k, (_, at) in self._known.items() if now - at >= KNOWN_TTL]:
            del self._known[key]
        for key in [k for k, at in self._last_touch.items() if now - at >= TOUCH_INTERVAL]:
            del self._last_touch[key]

    # ---------- the owner's changes ----------

    async def create(self, account_id: str, name: str) -> bool:
        """False when the name is already there, switched off or not."""
        async with self._db.tx() as s:
            return await repo.add(s, account_id, name)

    async def set_retired(self, account_id: str, name: str, retired: bool) -> bool:
        """Switches the agent off or back on; this process follows at once. False when there is no such agent."""
        async with self._db.tx() as s:
            found = await repo.set_retired(s, account_id, name, retired)
        self._changes += 1
        self._known.pop((account_id, name), None)
        return found

    # ---------- last seen ----------

    def _maybe_touch(self, account_id: str, name: str, token_id: str | None, tool: str | None) -> None:
        key, now = (account_id, name), self._clock()
        last = self._last_touch.get(key)
        if last is not None and now - last < TOUCH_INTERVAL:
            return
        self._last_touch[key] = now
        task = asyncio.create_task(self._touch(account_id, name, token_id, tool))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _touch(self, account_id: str, name: str, token_id: str | None, tool: str | None) -> None:
        try:
            async with self._db.tx() as s:
                await repo.touch(s, account_id, name, token_id, tool)
        except Exception:  # last_seen_at is best effort
            logger.debug("touch_agent_failed")
