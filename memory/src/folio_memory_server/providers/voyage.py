"""Voyage AI 임베딩·리랭커."""

from __future__ import annotations

import time

import httpx

from .base import Usage


class VoyageEmbedder:
    URL = "https://api.voyageai.com/v1/embeddings"

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None):
        self.model = model
        self._key = api_key
        self._http = client or httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0))

    def embed(self, texts, input_type):
        started = time.perf_counter()
        out: list[list[float]] = []
        tokens = 0
        for i in range(0, len(texts), 128):
            batch = texts[i : i + 128]
            r: httpx.Response | None = None
            for attempt in range(3):
                try:
                    r = resp = self._http.post(
                        self.URL,
                        headers={"Authorization": f"Bearer {self._key}"},
                        json={"input": batch, "model": self.model, "input_type": input_type},
                    )
                    if resp.status_code == 429 and attempt < 2:
                        time.sleep(2**attempt)
                        continue
                    resp.raise_for_status()
                    break
                except httpx.TransportError:
                    if attempt == 2:
                        raise
                    time.sleep(0.5)
            if r is None:
                raise RuntimeError("voyage embed: no response")
            body = r.json()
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
        self._http = client or httpx.Client(timeout=httpx.Timeout(timeout, connect=2.0))

    def rerank(self, query, docs, top_k):
        if not docs:
            return [], None
        started = time.perf_counter()
        try:
            r = self._http.post(
                self.URL,
                headers={"Authorization": f"Bearer {self._key}"},
                json={"query": query, "documents": docs, "model": self.model, "top_k": top_k},
                timeout=self._timeout,
            )
            r.raise_for_status()
            body = r.json()
        except Exception:
            return None, Usage("voyage", self.model, "rerank", latency_ms=int((time.perf_counter() - started) * 1000))
        order = [(d["index"], float(d["relevance_score"])) for d in body["data"]]
        return order, Usage(
            "voyage",
            self.model,
            "rerank",
            input_tokens=(body.get("usage") or {}).get("total_tokens", 0),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
