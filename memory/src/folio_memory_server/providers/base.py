"""바깥 모델의 공통 모양. 진짜(Voyage·Anthropic)와 가짜가 같은 모양을 낸다."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

DIM = 1024


@dataclass
class Usage:
    provider: str
    model: str
    purpose: str
    input_tokens: int = 0
    output_tokens: int = 0
    rate_limited: bool = False
    latency_ms: int = 0


class Embedder(Protocol):
    model: str

    def embed(self, texts: list[str], input_type: str) -> tuple[list[list[float]], Usage]: ...


class Reranker(Protocol):
    def rerank(self, query: str, docs: list[str], top_k: int) -> tuple[list[tuple[int, float]] | None, Usage | None]: ...


# ── 가짜: 글자 2개 조각을 해시해 1024차원에 뿌린다 (결정적, 비슷한 글은 비슷한 벡터) ──
