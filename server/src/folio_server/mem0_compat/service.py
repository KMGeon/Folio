"""mem0 Platform shapes ↔ the memory service. The mapping rules live here and nowhere else."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from typing import Any

from folio_server.auth.principal import Principal
from folio_server.db.engine import Database
from folio_server.db.models import Mem0Event
from folio_server.mem0_compat import repo
from folio_server.mem0_compat.schemas import AddIn, Message, SearchIn
from folio_server.memory_gateway.service import MEMORY_API, MemoryClient

logger = logging.getLogger(__name__)

MAX_EPISODE_CHARS = 20_000  # memory's EpisodeIn.body limit
MAX_TOP_K = 20  # memory's recall top_k limit (mem0 allows up to 1000)
UNNAMED = "unnamed"  # the counter's agent for a token without an agent name


class Mem0Refused(Exception):
    """An answer in mem0's error shape: {"error": ..., "details": {"message": ...}}."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message

    def body(self) -> dict:
        reason = {400: "400 Bad Request", 404: "404 Not Found", 502: "502 Bad Gateway", 504: "504 Gateway Timeout"}
        return {"error": reason.get(self.status, str(self.status)), "details": {"message": self.message}}


async def count(db: Database, route: str, p: Principal, agent_id: str | None = None) -> None:
    """Every call is counted and logged: the numbers say when this layer can go."""
    agent = (p.agent or agent_id or UNNAMED)[:60]
    now = datetime.now(UTC)
    logger.info("mem0_compat_used route=%s agent=%s", route, agent)
    async with db.tx() as s:
        await repo.count_call(s, now.date(), route, agent, now)


def _text(message: Message) -> str:
    if isinstance(message.content, str):
        return message.content
    parts: list[str] = []
    for part in message.content:
        text = part.get("text") if isinstance(part, dict) else None
        if isinstance(text, str):
            parts.append(text)
    return "\n".join(parts)


def episode_body(body: AddIn) -> str:
    """The conversation as one text: a "role: content" line per message."""
    lines = [f"{m.role}: {text}" for m in body.messages if (text := _text(m).strip())]
    if not lines:
        raise Mem0Refused(400, "messages have no text")
    rendered = "\n".join(lines)
    if len(rendered) > MAX_EPISODE_CHARS:
        raise Mem0Refused(400, f"messages are longer than {MAX_EPISODE_CHARS} characters")
    return rendered


def idempotency_key(body: AddIn) -> str:
    """The same add sent twice is the same episode."""
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "mem0:" + hashlib.sha256(canonical.encode()).hexdigest()[:40]


def profile_for(p: Principal, agent_id: str | None, profiles: dict[str, str]) -> str | None:
    """A token's lock is applied by memory itself; otherwise the configured profile of the agent_id."""
    if p.profile or not agent_id:
        return None
    return profiles.get(agent_id)


def filter_agent(filters: dict[str, Any]) -> str | None:
    """The agent_id a search filter names plainly ({"agent_id": "x"} or inside AND); None otherwise."""
    value = filters.get("agent_id")
    if isinstance(value, str):
        return value
    for clause in filters.get("AND") or []:
        if isinstance(clause, dict) and isinstance(clause.get("agent_id"), str):
            return clause["agent_id"]
    return None


def _refused_by_memory(status: int, data: Any) -> Mem0Refused:
    detail = data.get("detail") if isinstance(data, dict) else None
    message = detail if isinstance(detail, str) else f"memory answered HTTP {status}"
    return Mem0Refused(400 if status < 500 else 502, message)


async def add(memory: MemoryClient, db: Database, p: Principal, body: AddIn, profiles: dict[str, str]) -> Mem0Event:
    episode: dict[str, Any] = {
        "body": episode_body(body),
        "idempotency_key": idempotency_key(body),
        "kind": "event",
        "agent": body.agent_id or p.agent,
    }
    if body.run_id:
        episode["session_id"] = body.run_id
    profile = profile_for(p, body.agent_id, profiles)
    if profile:
        episode["profile"] = profile
    status, data = await memory.call_json(p, "POST", f"{MEMORY_API}/episodes", json={k: v for k, v in episode.items() if v is not None})
    if status != 200 or not isinstance(data, dict):
        raise _refused_by_memory(status, data)
    result = {"episode_id": data.get("id"), "created": data.get("created"), "profile": data.get("profile")}
    async with db.tx() as s:
        return await repo.add_event(s, p.account_id, p.token_id, result)


def event_out(event: Mem0Event) -> dict:
    """GET /v1/event/{id}/ — an event exists only once memory has written the episode."""
    at = event.created_at.isoformat()
    episode = event.result.get("episode_id")
    return {
        "id": str(event.id),
        "event_id": str(event.id),
        "event_type": "ADD",
        "status": "SUCCEEDED",
        "payload": event.result,
        "results": [{"id": f"episode:{episode}", "event": "ADD"}] if episode is not None else [],
        "created_at": at,
        "updated_at": at,
    }


def _result(row: dict, p: Principal) -> dict:
    meta = {k: row.get(k) for k in ("source_type", "title", "page", "repo", "profile", "episode_kind") if row.get(k) is not None}
    evidence = row.get("evidence")
    if isinstance(evidence, list) and evidence:
        # The notes behind a page result. `memory` stays the page text: mem0 clients store and show it as it is.
        meta["evidence"] = evidence
    return {
        "id": row.get("id"),
        "memory": row.get("text") or "",
        "score": row.get("score"),
        "user_id": p.memory_account,
        "agent_id": row.get("agent"),
        "metadata": meta,
        "categories": [],
        "expiration_date": None,
        "created_at": row.get("date"),
        "updated_at": row.get("date"),
    }


async def search(memory: MemoryClient, p: Principal, body: SearchIn, profiles: dict[str, str]) -> dict:
    recall: dict[str, Any] = {"query": body.query, "top_k": min(body.top_k, MAX_TOP_K)}
    if body.threshold is not None:
        recall["min_score"] = body.threshold
    if body.rerank is not None:
        recall["rerank"] = body.rerank
    profile = profile_for(p, filter_agent(body.filters), profiles)
    if profile:
        recall["profile"] = profile
    status, data = await memory.call_json(p, "POST", f"{MEMORY_API}/recall", json=recall)
    if status != 200 or not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise _refused_by_memory(status, data)
    return {"results": [_result(r, p) for r in data["results"] if isinstance(r, dict)]}
