"""모델의 공개 단가 (100만 토큰에 몇 달러). 쓴 토큰에 곱해 비용을 어림한다 (admin/usage.py).

- 회사의 보통 요금만 적는다. 무료 토큰, 묶음 처리 할인, 계약 할인은 모른다: 실제 청구는 이보다 작을 수 있다.
- 여기 없는 모델은 비용을 비워 둔다. 짐작한 값을 넣지 않는다.
- 단가가 바뀌면 지난 사용량의 비용도 새 단가로 다시 어림된다.

- 캐시 단가는 우리가 캐시를 거는 회사(Anthropic)에만 적는다. 없는 모델은 캐시에서 읽은 토큰도 보통 입력 단가로 센다.

2026-12-31에 확인한 곳 (Anthropic의 캐시 단가는 2027-01-02):
https://platform.claude.com/docs/en/about-claude/pricing · https://docs.voyageai.com/docs/pricing
https://developers.openai.com/api/docs/pricing · https://ai.google.dev/gemini-api/docs/pricing
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Long:
    """한 번에 읽는 토큰이 over를 넘으면 그 호출 전체에 붙는 단가."""

    over: int
    input: float
    output: float
    cache_read: float | None = None
    cache_write: float | None = None


@dataclass(frozen=True)
class Price:
    input: float
    output: float = 0.0
    long: Long | None = None
    # 입력 가운데 캐시에서 읽은 토큰과 캐시에 쓴 토큰의 단가. 비어 있으면 보통 입력 단가로 센다
    cache_read: float | None = None
    cache_write: float | None = None


def _claude(input: float, output: float, cache_read: float, long: Long | None = None) -> Price:
    """캐시에 쓰는 값은 1시간 두는 값(입력의 두 배)이다. 우리는 1시간짜리만 쓴다 (providers/llm/anthropic.py)."""
    return Price(input, output, long, cache_read, input * 2)


def _openai(input: float, output: float) -> Price:
    """272,000 토큰을 넘으면 읽기는 두 배, 쓰기는 1.5배."""
    return Price(input, output, Long(272_000, input * 2, output * 1.5))


PRICES: dict[str, Price] = {
    # Anthropic
    "claude-fable-5-2": _claude(8, 40, 0.20),
    "claude-fable-5-1": _claude(10, 50, 0.25),
    "claude-fable-5": _claude(10, 50, 1),
    "claude-opus-5-6": _claude(4, 20, 0.20),
    "claude-opus-5-5": _claude(4, 20, 0.20),
    "claude-opus-5": _claude(5, 25, 0.50),
    "claude-opus-4-8": _claude(5, 25, 0.50),
    "claude-opus-4-7": _claude(5, 25, 0.50),
    "claude-opus-4-6": _claude(5, 25, 0.50),
    "claude-opus-4-5": _claude(5, 25, 0.50),
    "claude-sonnet-5-6": _claude(2, 10, 0.10),
    "claude-sonnet-5-5": _claude(2, 10, 0.10),
    "claude-sonnet-5": _claude(2, 10, 0.20),
    "claude-sonnet-4-6": _claude(3, 15, 0.30),
    "claude-sonnet-4-5": _claude(3, 15, 0.30),
    "claude-haiku-5-5": _claude(0.10, 0.50, 0.01, Long(100_000, 0.50, 2.50, 0.05, 1.0)),
    "claude-haiku-4-5": _claude(1, 5, 0.10),
    # Voyage
    "voyage-4-large": Price(0.12),
    "voyage-4": Price(0.06),
    "voyage-4-lite": Price(0.02),
    "rerank-3": Price(0.05),
    "rerank-3-lite": Price(0.02),
    "rerank-2.5": Price(0.05),
    "rerank-2.5-lite": Price(0.02),
    # OpenAI
    "gpt-6.3-astra": _openai(8, 40),
    "gpt-6.2-astra": _openai(8, 40),
    "gpt-6-astra": _openai(10, 50),
    "gpt-6.2-sol": _openai(2, 10),
    "gpt-6.1-sol": _openai(2, 10),
    "gpt-6-sol": _openai(2, 10),
    "gpt-6.1-terra": _openai(1, 5),
    "gpt-6-luna": _openai(0.10, 0.50),
    "gpt-5.6-sol": _openai(5, 30),
    "gpt-5.6-terra": _openai(2, 12),
    "gpt-5.6-luna": _openai(0.20, 1.20),
    "gpt-5.5": _openai(5, 30),
    "gpt-5.4": _openai(2.50, 15),
    "gpt-5.4-mini": Price(0.75, 4.50),
    "gpt-5.4-nano": Price(0.20, 1.25),
    "text-embedding-3-small": Price(0.02),
    "text-embedding-3-large": Price(0.13),
    # Google. 3.8-flash와 3.6-flash는 2027-01-01부터의 단가다 (그 전에는 절반)
    "gemini-4-carbon": Price(4, 20),
    "gemini-4-neon": Price(3, 15),
    "gemini-4-hydrogen": Price(1.50, 7.50),
    "gemini-3.8-flash": Price(1.50, 7.50),
    "gemini-3.6-flash": Price(1.50, 7.50),
    "gemini-3.5-flash-lite": Price(0.30, 2.50),
    "gemini-3.1-pro-preview": Price(2, 12, Long(200_000, 4, 18)),
    "gemini-3.1-flash-lite": Price(0.25, 1.50),
    "gemini-2.5-flash-lite": Price(0.10, 0.40),
    "gemini-embedding-2": Price(0.20),
    "gemini-embedding-001": Price(0.15),
}
