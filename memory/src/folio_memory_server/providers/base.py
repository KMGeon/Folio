"""바깥 모델의 공통 모양. 진짜(Voyage·Anthropic)와 가짜가 같은 모양을 낸다."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .http import ProviderError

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


class NotConfigured(RuntimeError):
    """이 일을 할 AI가 아직 설정되지 않았다."""


class OutputTruncated(RuntimeError):
    """답이 출력 한도에서 잘렸다. 같은 입력으로는 또 잘리므로 부르는 쪽이 입력을 줄여 다시 한다.

    돈은 이미 냈으므로 usage를 들고 간다."""

    def __init__(self, purpose: str, usage: Usage):
        super().__init__(f"{purpose}: output limit reached")
        self.usage = usage


class InputTooLong(ProviderError):
    """보낸 글이 모델의 입력 한도를 넘어 회사가 거절했다. 같은 크기로는 또 거절되므로 부르는 쪽이 입력을 줄여 다시 한다.

    거절된 요청은 돈이 나가지 않아 usage가 없다. 줄일 줄 모르는 흐름에는 지금까지처럼 ProviderError로 보인다."""


class Embedder(Protocol):
    model: str

    def embed(self, texts: list[str], input_type: str) -> tuple[list[list[float]], Usage]: ...


class Reranker(Protocol):
    def rerank(self, query: str, docs: list[str], top_k: int) -> tuple[list[tuple[int, float]] | None, Usage | None]: ...


# ── 가짜: 글자 2개 조각을 해시해 1024차원에 뿌린다 (결정적, 비슷한 글은 비슷한 벡터) ──
