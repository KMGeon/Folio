"""
Folio Client
============

Same async interface as ``Mem0Client`` for a self-hosted Folio memory server
(https://github.com/KMGeon/Folio), so the benchmarks run unchanged.

Folio's unit is a conversation session, not a message pair, so consecutive
``add`` calls with the same user and timestamp are joined into one note. Folio
takes at most 20,000 characters per note; a longer session becomes several
notes, cut between messages. Notes are sent in the background and ``search``
waits until every note of that user is stored.

Folio returns at most 20 results per search, whatever ``top_k`` asks for.

Env vars:
    FOLIO_BENCH_URL    memory server base URL
    MEMORY_ADMIN_KEY   API key of that server
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)

PART_CHARS = 18000  # room for the header under Folio's 20,000 limit
MAX_TOP_K = 20
RERANK_TRIES = int(os.getenv("FOLIO_RERANK_TRIES", "4"))  # 검색 시간을 잴 때는 1: 다시 물은 시간이 섞이지 않게


def profile_for(user_id: str) -> str:
    """Folio profile names are ``[a-z0-9][a-z0-9-]{0,39}``."""
    head = re.sub(r"[^a-z0-9]+", "-", user_id.lower())[:24].strip("-")
    return f"{head}-{hashlib.sha256(user_id.encode()).hexdigest()[:12]}"


def split_parts(lines: list[str], size: int = PART_CHARS) -> list[str]:
    """Join lines into bodies of at most ``size`` characters. Only a line longer than that is cut."""
    parts, buf = [], ""
    for line in lines:
        for piece in (line[i : i + size] for i in range(0, len(line), size)):
            if buf and len(buf) + 1 + len(piece) > size:
                parts.append(buf)
                buf = piece
            else:
                buf = f"{buf}\n{piece}" if buf else piece
    if buf:
        parts.append(buf)
    return parts


class FolioClient:
    def __init__(self, max_retries: int = 6, timeout: float = 300.0, **_: Any):
        self.host = os.environ["FOLIO_BENCH_URL"].rstrip("/")
        self._headers = {"Authorization": f"Bearer {os.environ['MEMORY_ADMIN_KEY']}"}
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self.max_retries = max_retries
        self._session: aiohttp.ClientSession | None = None
        self._open: dict[str, tuple[int | None, list[str]]] = {}  # user -> the session still being received
        self._count: dict[str, int] = defaultdict(int)
        self._sent: dict[str, list[asyncio.Task]] = defaultdict(list)
        self._writes = asyncio.Semaphore(int(os.getenv("FOLIO_ADD_JOBS", "8")))
        self._reads = asyncio.Semaphore(int(os.getenv("FOLIO_SEARCH_JOBS", "3")))

    async def __aenter__(self) -> FolioClient:
        self._session = aiohttp.ClientSession(headers=self._headers, timeout=self._timeout)
        return self

    async def __aexit__(self, *exc: Any) -> None:
        for user_id in list(self._open):
            self._flush(user_id)
        await asyncio.gather(*(t for ts in self._sent.values() for t in ts), return_exceptions=True)
        if self._session:
            await self._session.close()

    async def _post(self, path: str, payload: dict) -> dict:
        assert self._session
        for attempt in range(self.max_retries):
            try:
                async with self._session.post(f"{self.host}{path}", json=payload) as resp:
                    if resp.status >= 400:
                        raise RuntimeError(f"HTTP {resp.status}: {(await resp.text())[:200]}")
                    return await resp.json()
            except Exception as exc:
                logger.warning("%s attempt %d/%d failed: %s", path, attempt + 1, self.max_retries, str(exc)[:300])
                if attempt == self.max_retries - 1:
                    raise
                await asyncio.sleep(3 * (attempt + 1))
        raise AssertionError

    async def add(self, messages: list[dict], user_id: str, timestamp: int | None = None, **_: Any) -> dict:
        # LoCoMo lines already start with the speaker's name
        named = user_id.startswith("locomo_")
        lines = [m["content"] if named else f"{m['role']}: {m['content']}" for m in messages]
        if user_id in self._open and self._open[user_id][0] != timestamp:
            self._flush(user_id)
        self._open.setdefault(user_id, (timestamp, []))[1].extend(lines)
        return {"results": []}

    def _flush(self, user_id: str) -> None:
        if user_id not in self._open:
            return
        timestamp, lines = self._open.pop(user_id)
        n = self._count[user_id]
        self._count[user_id] += 1
        when = datetime.fromtimestamp(timestamp, UTC) if timestamp is not None else None
        parts = split_parts(lines)
        for i, body in enumerate(parts):
            part = f", part {i + 1}/{len(parts)}" if len(parts) > 1 else ""
            header = f"[{when:%Y-%m-%d %H:%M}] " if when else ""
            payload = {
                "body": f"{header}Conversation session{part}:\n{body}",
                "idempotency_key": f"{user_id}:{n}:{i}",
                "kind": "note",
                "profile": profile_for(user_id),
                "session_id": f"{user_id}:{n}",
                "agent": "bench",
            }
            if when:
                payload["occurred_at"] = when.isoformat()
            self._sent[user_id].append(asyncio.create_task(self._store(payload)))

    async def _store(self, payload: dict) -> None:
        async with self._writes:
            await self._post("/api/memory/episodes", payload)

    async def search(self, query: str, user_id: str, top_k: int = 200, **_: Any) -> list[dict]:
        self._flush(user_id)
        await asyncio.gather(*self._sent[user_id])  # a note that could not be stored stops the run
        async with self._reads:
            # Folio skips reranking when the provider is slow; ask again rather than score that search
            for attempt in range(RERANK_TRIES):
                res = await self._post(
                    "/api/memory/recall",
                    {"query": query[:4000], "top_k": min(top_k, MAX_TOP_K), "profile": profile_for(user_id), "rerank": True},
                )
                rows = res["results"]
                if not rows or rows[0].get("score_kind") == "rerank":
                    break
                if attempt + 1 == RERANK_TRIES:
                    break
                logger.warning("RERANK_RETRY user=%s attempt=%d", user_id, attempt + 1)
                await asyncio.sleep(2 * (attempt + 1))
        if not rows or rows[0].get("score_kind") != "rerank":
            logger.warning("NO_RERANK user=%s results=%d kind=%s", user_id, len(rows), rows[0].get("score_kind") if rows else None)
        out = []
        for r in rows:
            item = {"memory": r["text"], "score": r["score"], "id": r["id"]}
            if r.get("date"):
                item["created_at"] = datetime.fromisoformat(r["date"]).astimezone(UTC).isoformat()
            out.append(item)
        return out
