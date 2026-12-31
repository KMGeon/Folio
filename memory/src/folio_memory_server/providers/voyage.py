"""Voyage AI 임베딩·리랭커."""

from __future__ import annotations

import time

import httpx

from .base import Usage
from .http import ProviderError, call, connect


class VoyageEmbedder:
    URL = "https://api.voyageai.com/v1/embeddings"

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None):
        self.model = model
        self._key = api_key
        self._http = client or connect(20.0)

    def embed(self, texts: list[str], input_type: str):
        started = time.perf_counter()
        out: list[list[float]] = []
        tokens = 0
        for i in range(0, len(texts), 128):
            batch = texts[i : i + 128]
            body = call(
                self._http,
                "Voyage",
                "POST",
                self.URL,
                headers={"Authorization": f"Bearer {self._key}"},
                json={"input": batch, "model": self.model, "input_type": input_type},
            )
            out.extend(d["embedding"] for d in sorted(body["data"], key=lambda d: d["index"]))
            tokens += (body.get("usage") or {}).get("total_tokens", 0)
        return out, Usage(
            "voyage",
            self.model,
            "embed" if input_type == "document" else "recall_embed",
            input_tokens=tokens,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


class VoyageReranker:
    URL = "https://api.voyageai.com/v1/rerank"

    def __init__(self, api_key: str, model: str, timeout: float, client: httpx.Client | None = None):
        self.model = model
        self._key = api_key
        self._timeout = timeout
        self._http = client or connect(20.0)

    def rerank(self, query: str, docs: list[str], top_k: int):
        if not docs:
            return [], None
        started = time.perf_counter()
        body = call(
            self._http,
            "Voyage",
            "POST",
            self.URL,
            headers={"Authorization": f"Bearer {self._key}"},
            json={"query": query, "documents": docs, "model": self.model, "top_k": top_k},
            timeout=self._timeout,  # 연결은 임베딩과 함께 쓰고, 기다리는 시간은 따로다
            attempts=1,  # 검색이 기다리는 중이다. 다시 보내느니 원래 순위로 답한다
        )
        try:
            order = [(int(d["index"]), float(d["relevance_score"])) for d in body["data"]]
        except (KeyError, TypeError, ValueError):
            raise ProviderError("Voyage", None, "재정렬 답을 이해할 수 없습니다") from None
        return order, Usage(
            "voyage",
            self.model,
            "rerank",
            input_tokens=(body.get("usage") or {}).get("total_tokens", 0),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
