"""쓸 수 있는 AI 회사 한 벌: 무엇을 할 수 있고, 키가 어느 환경 변수에 있고, 어떻게 만드는지. 회사를 더할 때 고칠 곳은 여기다."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Literal

import anthropic
import httpx

from . import gemini, openai
from .base import Embedder, Reranker, Usage
from .http import ProviderError
from .llm.anthropic import AnthropicLLM, ping
from .llm.prompting import PromptLLM
from .llm.split import SplitLLM
from .voyage import VoyageEmbedder, VoyageReranker

ProviderId = Literal["openai", "anthropic", "gemini", "voyage"]
Models = dict[str, list[str]]  # {"llm": [...], "embed": [...]}


@dataclass(frozen=True)
class LlmChoice:
    provider: ProviderId  # 노트 뽑기와 하루 요약
    extract_model: str
    dream_provider: ProviderId  # 페이지 정리
    dream_model: str


@dataclass(frozen=True)
class Preset:
    """정리를 맡길 회사 하나만 고르면 함께 정해지는 모델 한 벌. 검색용 모델이 없는 회사는 다른 회사와 짝을 짓는다."""

    extract_model: str
    dream_model: str
    embed_provider: ProviderId
    embed_model: str


@dataclass(frozen=True)
class Provider:
    label: str
    key_setting: str  # config.Settings의 칸 이름
    models: Callable[[str, httpx.Client], Models]
    ping: Callable[[str], Usage]  # 가장 싼 진짜 요청 한 번. 모델 목록은 잔액이 없어도 답하므로 점검에 쓸 수 없다
    llm: Callable[[str, str, str], PromptLLM] | None = None  # (key, extract_model, dream_model)
    embedder: Callable[[str, str, httpx.Client | None], Embedder] | None = None  # (key, model, 연결)
    reranker: Callable[[str, str, float, httpx.Client | None], Reranker] | None = None  # (key, model, timeout, 연결)
    preset: Preset | None = None  # 정리를 맡길 수 있는 회사만


def _anthropic_models(key: str, client: httpx.Client) -> Models:
    try:
        with anthropic.Anthropic(api_key=key, timeout=20, max_retries=1) as c:
            return {"llm": [m.id for m in c.models.list(limit=100)], "embed": []}
    except anthropic.APIStatusError as e:
        raise ProviderError(
            "Anthropic", e.status_code, "API 키를 확인해 주세요" if e.status_code in (401, 403) else "요청이 거절되었습니다"
        ) from None
    except anthropic.APIConnectionError:
        raise ProviderError("Anthropic", None, "연결할 수 없습니다") from None


def _embed_ping(make: Callable[[str, str], Embedder], model: str) -> Callable[[str], Usage]:
    return lambda key: replace(make(key, model).embed(["ok"], "query")[1], purpose="check")


def _voyage_models(key: str, client: httpx.Client) -> Models:
    # 모델 목록 API가 없다. 짧은 글 하나로 키를 확인하고, 1,024차원을 내는 모델을 적어 둔다.
    VoyageEmbedder(key, "voyage-4-lite", client).embed(["ok"], "query")
    return {"llm": [], "embed": ["voyage-4-lite", "voyage-4", "voyage-4-large"]}


PROVIDERS: dict[ProviderId, Provider] = {
    "openai": Provider(
        "OpenAI",
        "openai_api_key",
        openai.models,
        _embed_ping(openai.OpenAIEmbedder, "text-embedding-3-small"),
        openai.OpenAILLM,
        openai.OpenAIEmbedder,
        preset=Preset("gpt-6-luna", "gpt-6.2-sol", "openai", "text-embedding-3-small"),
    ),
    "anthropic": Provider(
        "Anthropic",
        "anthropic_api_key",
        _anthropic_models,
        lambda key: ping(key, "claude-haiku-5-5"),
        AnthropicLLM,
        preset=Preset("claude-haiku-5-5", "claude-sonnet-5-5", "voyage", "voyage-4-lite"),
    ),
    "gemini": Provider(
        "Google Gemini",
        "gemini_api_key",
        gemini.models,
        _embed_ping(gemini.GeminiEmbedder, "gemini-embedding-2"),
        gemini.GeminiLLM,
        gemini.GeminiEmbedder,
        preset=Preset("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini", "gemini-embedding-2"),
    ),
    "voyage": Provider(
        "Voyage AI",
        "voyage_api_key",
        _voyage_models,
        _embed_ping(VoyageEmbedder, "voyage-4-lite"),
        None,
        VoyageEmbedder,
        VoyageReranker,
    ),
}


def build_llm(keys: Mapping[ProviderId, str], choice: LlmChoice) -> PromptLLM | SplitLLM:
    """고른 회사로 정리용 모델을 만든다. 두 일의 회사가 다르면 나눠 맡긴다. 키와 정리 기능은 부르는 쪽이 확인한다."""

    def make(provider: ProviderId, extract_model: str, dream_model: str) -> PromptLLM:
        factory = PROVIDERS[provider].llm
        assert factory is not None
        return factory(keys[provider], extract_model, dream_model)

    if choice.provider == choice.dream_provider:
        return make(choice.provider, choice.extract_model, choice.dream_model)
    return SplitLLM(
        make(choice.provider, choice.extract_model, choice.extract_model),
        make(choice.dream_provider, choice.dream_model, choice.dream_model),
    )


def embed_label(provider: ProviderId, model: str) -> str:
    """색인에 적는 모델 이름. Voyage는 예전 색인과 같게 모델 이름만."""
    return model if provider == "voyage" else f"{provider}/{model}"
