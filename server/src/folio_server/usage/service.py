"""Usage: memory keeps the AI call and search records; the server reads them and adds what only it knows."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError

from folio_server.agents import service as agents
from folio_server.auth.principal import Principal
from folio_server.db.engine import Database
from folio_server.inbox.repo import InboxStore
from folio_server.memory_gateway.service import MEMORY_API, MemoryClient, MemoryUnavailable
from folio_server.usage.schemas import AgentsUsage, AgentTraces, AgentUsage, LetterCount, MemoryAgents, NoteFates, Usage


async def _read[M: BaseModel](memory: MemoryClient, p: Principal, path: str, days: int, shape: type[M]) -> M:
    """Memory's answer, checked against the shape it promises; anything else is a 502."""
    status, data = await memory.call_json(p, "GET", f"{MEMORY_API}{path}", params={"days": days}, timeout_s=30.0)
    if status != 200 or not isinstance(data, dict):
        raise MemoryUnavailable(502, f"기억 서버가 사용량을 주지 않았습니다 (HTTP {status})")
    try:
        return shape.model_validate(data)
    except ValidationError:
        raise MemoryUnavailable(502, "기억 서버의 사용량 모양이 약속과 다릅니다") from None


async def read_usage(memory: MemoryClient, p: Principal, days: int) -> Usage:
    return await _read(memory, p, "/usage", days, Usage)


def _nothing(agent: str, days: int) -> AgentTraces:
    return AgentTraces(
        agent=agent,
        tools=[],
        recalls=[0] * days,
        recalls_auto=0,
        recalls_found=0,
        saved=[0] * days,
        sessions=[0] * days,
        sessions_total=0,
        hours=[0] * 24,
        notes=NoteFates(used=0, kept=0, held=0, unread=0),
        repos=[],
    )


async def read_agents(memory: MemoryClient, db: Database, inbox: InboxStore, p: Principal, days: int) -> AgentsUsage:
    """Every agent that left a trace in the days, and every agent that could have."""
    found = await _read(memory, p, "/usage/agents", days, MemoryAgents)
    start = datetime.fromisoformat(found.days[0]).replace(tzinfo=ZoneInfo(found.timezone))
    known, rows = await asyncio.gather(agents.list_agents(db, p.account_id), inbox.letters_by_day(p.account_id, start, found.timezone))
    table = {a.name: a for a in known}
    links: Counter[tuple[str, str]] = Counter()
    sent: dict[str, Counter[str]] = {}
    for sender, to, day, n in rows:
        links[sender, to] += n
        sent.setdefault(sender, Counter())[day] += n
    traces = {t.agent: t for t in found.agents}
    quiet = sorted(a.name for a in known if a.name not in traces and (not a.retired or a.name in sent))
    out = []
    for t in [*found.agents, *(_nothing(name, len(found.days)) for name in quiet)]:
        row, letters = table.get(t.agent or ""), sent.get(t.agent or "", Counter())
        out.append(
            AgentUsage(
                **dict(t),
                letters=[letters[d] for d in found.days],
                tool=row.tool if row else None,
                last_seen_at=row.last_seen_at if row else None,
                retired=row.retired if row else False,
            )
        )
    return AgentsUsage(
        timezone=found.timezone,
        days=found.days,
        recalls_since=found.recalls_since,
        agents=out,
        letters=[LetterCount(from_agent=a, to_agent=b, n=n) for (a, b), n in links.most_common()],
    )
