from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, SecretStr, StringConstraints

from folio_memory_server.providers.http import Reason
from folio_memory_server.providers.registry import ProviderId

# 주소 조각으로도 쓰이므로(Gemini) 글자를 좁게 받는다
ModelName = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:\-]{0,99}$")]

ApiKey = Annotated[SecretStr, StringConstraints(min_length=8, max_length=500)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class LlmIn(_In):
    provider: ProviderId
    extract_model: ModelName
    dream_provider: ProviderId | None = None  # 비면 provider와 같다
    dream_model: ModelName


class EmbedIn(_In):
    provider: ProviderId
    model: ModelName


class KeyIn(_In):
    key: ApiKey


class SetupIn(_In):
    """처음 설정: 정리를 맡길 회사 하나와, 아직 없는 키."""

    provider: ProviderId
    key: ApiKey | None = None  # 비면 이미 있는 키를 쓴다
    voyage_key: ApiKey | None = None


class KeyOut(BaseModel):
    source: str
    hint: str
    broken: bool


class StatusOut(BaseModel):
    """이 키로 마지막에 받은 답. other는 회사가 답했지만 까닭을 알 수 없는 거절."""

    state: Literal["ok"] | Reason | Literal["other"]
    at: datetime


class PresetOut(BaseModel):
    """이 회사를 고르면 함께 정해지는 모델."""

    extract_model: str
    dream_model: str
    embed_provider: ProviderId
    embed_model: str


class ProviderOut(BaseModel):
    id: ProviderId
    label: str
    llm: bool
    embed: bool
    rerank: bool
    preset: PresetOut | None
    key: KeyOut | None
    status: StatusOut | None  # 키가 없거나, 그 키로 최근에 부른 적이 없으면 비어 있다


class LlmOut(BaseModel):
    provider: ProviderId
    extract_model: str
    dream_provider: ProviderId
    dream_model: str


class EmbedOut(BaseModel):
    provider: ProviderId
    model: str


class RerankOut(BaseModel):
    """찾은 기억의 순위를 다시 매기는 모델. 할 수 있는 회사의 키가 있으면 저절로 켜진다."""

    provider: ProviderId
    model: str


class SwitchOut(BaseModel):
    """검색용 모델을 바꾸는 중: 몇 조각까지 했는지."""

    provider: ProviderId
    model: str
    done: int
    total: int
    error: str | None


class IndexOut(BaseModel):
    chunks: int
    chars: int


class AiOut(BaseModel):
    fake: bool
    can_save_keys: bool
    providers: list[ProviderOut]
    llm: LlmOut | None
    embed: EmbedOut | None
    rerank: RerankOut | None
    switching: SwitchOut | None
    index: IndexOut


class ModelsOut(BaseModel):
    llm: list[str]
    embed: list[str]
