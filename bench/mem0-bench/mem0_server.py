"""mem0 오픈소스판(mem0ai 라이브러리)을 HTTP 로 연다. 저장소는 mem0 도구의 기본값인 Qdrant 를 쓴다."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

import anyio.to_thread
from fastapi import FastAPI
from mem0 import Memory
from pydantic import BaseModel

BASE = os.environ["BENCH_PROXY_URL"] + "/mem0/v1"
memory = Memory.from_config(
    {
        "vector_store": {
            "provider": "qdrant",
            "config": {"host": "127.0.0.1", "port": int(os.getenv("QDRANT_PORT", "6343")), "collection_name": "bench", "embedding_model_dims": 1024},
        },
        "llm": {"provider": "openai", "config": {"model": "deepseek", "api_key": "proxy", "openai_base_url": BASE, "max_tokens": 32000}},
        "embedder": {"provider": "openai", "config": {"model": "voyage", "api_key": "proxy", "openai_base_url": BASE, "embedding_dims": 1024}},
        "history_db_path": os.environ["MEM0_HISTORY_DB"],
    }
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    anyio.to_thread.current_default_thread_limiter().total_tokens = 200  # 기본 40개로는 대화 여러 개를 함께 넣을 때 막힌다
    yield


app = FastAPI(lifespan=lifespan)


class Add(BaseModel):
    messages: list[dict]
    user_id: str
    date: str | None = None


class Search(BaseModel):
    query: str
    user_id: str
    top_k: int = 200


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/add")
def add(req: Add) -> dict:
    extra = {}
    if req.date:
        # 오픈소스판의 add() 는 대화 시각(timestamp)을 받지 않는다. 공개된 두 칸(prompt, metadata)으로 알려 준다
        extra = {
            "prompt": f"This conversation took place on {req.date}. Use {req.date} as the Observation Date, not today's date.",
            "metadata": {"session_date": req.date},
        }
    return memory.add(req.messages, user_id=req.user_id, **extra)


@app.post("/search")
def search(req: Search) -> dict:
    return memory.search(req.query, filters={"user_id": req.user_id}, top_k=req.top_k)
