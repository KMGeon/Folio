"""mem0 측정 도구에서 mem0 오픈소스판(mem0_server.py)을 부르는 연결부.

받은 대화는 먼저 파일(journal)에 적고, 그 사용자의 첫 검색 때 순서대로 mem0 에 넣는다.
어디까지 넣었는지도 적어 두므로 중간에 멈춰도 빠지거나 두 번 들어가지 않는다.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)


def day(timestamp: int | None) -> str | None:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%d") if timestamp is not None else None


class Mem0OssClient:
    def __init__(self, **_: Any):
        self.base = f"http://127.0.0.1:{os.getenv('MEM0_OSS_PORT', '8895')}"
        self.dir = Path(os.environ["BENCH_JOURNAL_DIR"])
        self.dir.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._ready: set[str] = set()
        self._users = asyncio.Semaphore(int(os.getenv("BENCH_INGEST_USERS", "16")))
        self._reads = asyncio.Semaphore(int(os.getenv("BENCH_SEARCH_JOBS", "3")))

    async def __aenter__(self) -> Mem0OssClient:
        self._http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800), connector=aiohttp.TCPConnector(limit=0))
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self._http.close()

    async def call(self, method: str, path: str, payload: dict | None = None, tries: int = 6) -> dict:
        for attempt in range(tries):
            try:
                async with self._http.request(method, self.base + path, json=payload) as resp:
                    if resp.status >= 400:
                        raise RuntimeError(f"HTTP {resp.status}: {(await resp.text())[:300]}")
                    return await resp.json(content_type=None)
            except (RuntimeError, aiohttp.ClientError, TimeoutError) as exc:
                logger.warning("RETRY %s %d/%d %s", path, attempt + 1, tries, str(exc)[:300])
                if attempt == tries - 1:
                    raise
                await asyncio.sleep(3 * (attempt + 1))
        raise AssertionError

    async def add(self, messages: list[dict], user_id: str, timestamp: int | None = None, **_: Any) -> dict:
        with open(self.dir / f"{user_id}.jsonl", "a") as f:
            f.write(json.dumps({"ts": timestamp, "messages": messages}, ensure_ascii=False) + "\n")
        return {"results": []}

    async def _prepare(self, user_id: str) -> None:
        async with self._locks[user_id]:
            done = self.dir / f"{user_id}.done"
            if user_id in self._ready or done.exists():
                self._ready.add(user_id)
                return
            async with self._users:
                rows = [json.loads(line) for line in open(self.dir / f"{user_id}.jsonl")]
                start = time.time()
                await self.ingest(user_id, rows, self.dir / f"{user_id}.sent")
                done.write_text(json.dumps({"start": start, "end": time.time(), "calls": len(rows)}))
            self._ready.add(user_id)

    async def search(self, query: str, user_id: str, top_k: int = 200, **_: Any) -> list[dict]:
        await self._prepare(user_id)
        async with self._reads:
            return await self.find(query, user_id, top_k)

    async def ingest(self, user_id: str, rows: list[dict], sent: Path) -> None:
        # 앞 대화에서 뽑은 기억을 보고 다음 것을 뽑으므로 한 사용자 안에서는 차례대로 넣는다
        for i in range(int(sent.read_text()) if sent.exists() else 0, len(rows)):
            await self.call("POST", "/add", {"messages": rows[i]["messages"], "user_id": user_id, "date": day(rows[i]["ts"])})
            sent.write_text(str(i + 1))

    async def find(self, query: str, user_id: str, top_k: int) -> list[dict]:
        res = await self.call("POST", "/search", {"query": query, "user_id": user_id, "top_k": top_k})
        out = []
        for r in res["results"]:
            item = {"memory": r["memory"], "score": r.get("score", 0), "id": r["id"]}
            date = (r.get("metadata") or {}).get("session_date")
            if date:
                item["created_at"] = f"{date}T00:00:00+00:00"
            out.append(item)
        return out
