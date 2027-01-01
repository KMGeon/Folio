"""모든 제품의 AI 호출이 지나가는 중계기. 모델과 생각 강도를 하나로 고정하고, 제품별 토큰을 기록한다.

키는 이 프로그램만 갖는다. 주소의 첫 칸이 제품 이름이다:
    http://127.0.0.1:9100/<제품>/v1/chat/completions   -> OpenGateway
    http://127.0.0.1:9100/<제품>/v1/embeddings         -> Voyage
임베딩은 밀려 있을 때만 여러 요청을 한 번에 묶는다. 한가할 때는 기다리지 않아 검색 시간이 늘지 않는다.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import deque

import aiohttp
from aiohttp import web

CHAT_URL = "https://apis.opengateway.ai/v1/chat/completions"
EMBED_URL = "https://api.voyageai.com/v1/embeddings"
MODEL = os.getenv("MEM0_BENCH_MODEL", "deepseek/deepseek-v4.1-flash-eco")
EFFORT = os.getenv("BENCH_EFFORT", "medium")
EMBED_MODEL = os.getenv("BENCH_EMBED_MODEL", "voyage-4-lite")
EMBED_RPM = int(os.getenv("BENCH_EMBED_RPM", "1200"))
CHAT_JOBS = int(os.getenv("BENCH_CHAT_JOBS", "400"))
LOG = os.environ["BENCH_PROXY_LOG"]
RETRY = {408, 409, 429, 500, 502, 503, 504, 529}
TRIES = 8


def log(**row) -> None:
    with open(LOG, "a") as f:
        f.write(json.dumps({"t": round(time.time(), 3), **row}) + "\n")


class Embedder:
    """요청을 묶어 Voyage 로 보낸다. 분당 호출 수를 넘기지 않는다."""

    def __init__(self, http: aiohttp.ClientSession):
        self.http, self.waiting = http, deque()
        self.wake, self.slots, self.sent = asyncio.Event(), asyncio.Semaphore(16), deque()
        self.task = asyncio.create_task(self.loop())

    async def embed(self, product: str, texts: list[str], fmt: str | None) -> tuple[list, int]:
        done = asyncio.get_running_loop().create_future()
        self.waiting.append((product, texts, fmt, done))
        self.wake.set()
        return await done

    async def loop(self) -> None:
        jobs = set()
        while True:
            await self.wake.wait()
            await self.slots.acquire()
            batch, count, chars = [], 0, 0
            while self.waiting:
                _, texts, fmt, _ = self.waiting[0]
                size = sum(map(len, texts))
                if batch and (fmt != batch[0][2] or count + len(texts) > 500 or chars + size > 400_000):
                    break
                batch.append(self.waiting.popleft())
                count, chars = count + len(texts), chars + size
            if not self.waiting:
                self.wake.clear()
            if not batch:
                self.slots.release()
                continue
            job = asyncio.create_task(self.send(batch))
            jobs.add(job)
            job.add_done_callback(jobs.discard)

    async def pace(self) -> None:
        while True:
            now = time.monotonic()
            while self.sent and now - self.sent[0] > 60:
                self.sent.popleft()
            if len(self.sent) < EMBED_RPM:
                self.sent.append(now)
                return
            await asyncio.sleep(60 - (now - self.sent[0]) + 0.01)

    async def send(self, batch: list) -> None:
        texts = [t or " " for _, ts, _, _ in batch for t in ts]
        body = {"input": texts, "model": EMBED_MODEL, "output_dimension": 1024}
        if batch[0][2] == "base64":
            body["encoding_format"] = "base64"
        try:
            for attempt in range(TRIES):
                await self.pace()
                try:
                    async with self.http.post(
                        EMBED_URL, json=body, headers={"Authorization": f"Bearer {os.environ['VOYAGE_API_KEY']}"}
                    ) as resp:
                        data = await resp.json(content_type=None)
                        if resp.status == 200:
                            break
                        log(kind="embed_error", status=resp.status, detail=str(data)[:200])
                        if resp.status not in RETRY:
                            raise RuntimeError(f"voyage {resp.status}")
                except (aiohttp.ClientError, TimeoutError) as exc:
                    log(kind="embed_error", status=0, detail=type(exc).__name__)
                await asyncio.sleep(min(30, 2**attempt))
            else:
                raise RuntimeError("voyage: 재시도 끝")
            vectors, total, at = [d["embedding"] for d in data["data"]], data["usage"]["total_tokens"], 0
            chars = sum(map(len, texts)) or 1
            for product, ts, _, done in batch:
                share = round(total * sum(len(t) or 1 for t in ts) / chars)
                log(kind="embed", product=product, n=len(ts), tokens=share)
                if not done.done():
                    done.set_result((vectors[at : at + len(ts)], share))
                at += len(ts)
        except Exception as exc:
            for *_, done in batch:
                if not done.done():
                    done.set_exception(RuntimeError(str(exc)))
        finally:
            self.slots.release()


class Slots:
    """동시에 보내는 수를 스스로 맞춘다. 한도에 걸리면 줄이고, 잘 되면 조금씩 늘린다. 제품끼리는 번갈아 보낸다."""

    def __init__(self, most: int):
        self.most, self.limit, self.busy, self.cut_at = most, 32.0, 0, 0.0
        self.queues: dict[str, deque] = {}

    async def take(self, product: str) -> None:
        turn = asyncio.get_running_loop().create_future()
        self.queues.setdefault(product, deque()).append(turn)
        self.fill()
        try:
            await turn
        except asyncio.CancelledError:  # 부른 쪽이 끊었다
            if turn.done() and not turn.cancelled():
                self.give(0)
            raise

    def fill(self) -> None:
        while self.busy < int(self.limit) and self.queues:
            product, queue = next(iter(self.queues.items()))
            turn = queue.popleft()
            del self.queues[product]
            if queue:
                self.queues[product] = queue
            if not turn.done():
                self.busy += 1
                turn.set_result(None)

    def give(self, status: int) -> None:
        self.busy -= 1
        if status == 200:
            # 한도를 처음 만날 때까지는 빨리, 그 뒤로는 천천히 늘린다
            self.limit = min(self.most, self.limit + (0.5 / self.limit if self.cut_at else 0.15))
        elif status == 429 and time.monotonic() - self.cut_at > 5:
            self.limit, self.cut_at = max(4, self.limit * 0.9), time.monotonic()
        self.fill()


async def embeddings(req: web.Request) -> web.Response:
    body = await req.json()
    texts = body["input"] if isinstance(body["input"], list) else [body["input"]]
    if not all(isinstance(t, str) for t in texts):
        return web.json_response({"error": {"message": "글만 받는다"}}, status=400)
    try:
        vectors, tokens = await req.app["embedder"].embed(req.match_info["product"], texts, body.get("encoding_format"))
    except RuntimeError as exc:
        return web.json_response({"error": {"message": str(exc)}}, status=502)
    return web.json_response(
        {
            "object": "list",
            "model": EMBED_MODEL,
            "data": [{"object": "embedding", "index": i, "embedding": v} for i, v in enumerate(vectors)],
            "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
        }
    )


async def chat(req: web.Request) -> web.Response:
    product, body = req.match_info["product"], await req.json()
    body.update(model=MODEL, reasoning_effort=EFFORT)
    body.pop("stream", None)
    status, raw, attempt, slots = 502, b"", 0, req.app["slots"]
    while attempt < TRIES:
        await slots.take(product)
        start = time.monotonic()
        try:
            async with req.app["http"].post(
                CHAT_URL, json=body, headers={"Authorization": f"Bearer {os.environ['OPENGATEWAY_API_KEY']}"}
            ) as resp:
                status, raw = resp.status, await resp.read()
            if status == 200:
                data = json.loads(raw)
                usage, details = data.get("usage") or {}, (data.get("usage") or {}).get("prompt_tokens_details") or {}
                log(
                    kind="chat", product=product, sec=round(time.monotonic() - start, 2), limit=int(slots.limit),
                    **{"in": usage.get("prompt_tokens"), "cached": details.get("cached_tokens"), "out": usage.get("completion_tokens")},
                    finish=data["choices"][0].get("finish_reason"),
                )
                break
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, IndexError) as exc:
            status, raw = 502, json.dumps({"error": {"message": type(exc).__name__}}).encode()
        finally:
            slots.give(status)
        log(kind="chat_error", product=product, status=status, detail=raw[:200].decode(errors="replace"))
        if status == 402:  # 잔액이 떨어졌다. 오류로 돌려주면 도구가 0점으로 적으므로 채워질 때까지 붙잡고 있는다
            await asyncio.sleep(60)
            continue
        if status not in RETRY:
            break
        if status == 429:  # 한도는 자리가 나면 풀린다. 횟수로 세지 않고 다시 줄을 선다
            await asyncio.sleep(1)
            continue
        await asyncio.sleep(min(30, 2**attempt))
        attempt += 1
    return web.Response(body=raw, status=status, content_type="application/json")


async def main() -> None:
    app = web.Application(client_max_size=64 * 2**20)
    app["http"] = aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=600), connector=aiohttp.TCPConnector(limit=0)
    )
    app["slots"], app["embedder"] = Slots(CHAT_JOBS), Embedder(app["http"])
    app.router.add_post("/{product}/v1/chat/completions", chat)
    app.router.add_post("/{product}/v1/embeddings", embeddings)
    app.router.add_get("/health", lambda _: web.Response(text="ok"))
    runner = web.AppRunner(app, access_log=None, handler_cancellation=True)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", int(os.getenv("BENCH_PROXY_PORT", "9100"))).start()
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
