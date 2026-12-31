"""지금 쓰는 AI 설정 읽기: 저장한 값(memory_ai_*) → 환경 변수 순서."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from folio_memory_server.ai import crypto
from folio_memory_server.config import Settings
from folio_memory_server.db.models import AiKey, AiSettings
from folio_memory_server.providers.registry import PROVIDERS, LlmChoice, ProviderId, embed_label

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmbedChoice:
    provider: ProviderId
    model: str

    @property
    def label(self) -> str:
        return embed_label(self.provider, self.model)


@dataclass(frozen=True)
class RerankChoice:
    provider: ProviderId
    model: str


@dataclass(frozen=True)
class KeyInfo:
    source: str  # "saved" | "env"
    hint: str  # 끝 4자리 (환경 변수 키는 빈 글)
    broken: bool = False  # 저장돼 있지만 지금 열쇠로 열 수 없다


@dataclass(frozen=True)
class AiConfig:
    version: int
    llm: LlmChoice | None
    embed: EmbedChoice | None
    next_embed: EmbedChoice | None
    rerank: RerankChoice | None  # 고르지 않는다. 할 수 있는 회사의 키가 있으면 저절로 정해진다
    info: dict[ProviderId, KeyInfo]
    keys: dict[ProviderId, str] = field(repr=False)


def row(s: Session, lock: bool = False) -> AiSettings:
    q = select(AiSettings).where(AiSettings.id == 1)
    return s.scalars(q.with_for_update() if lock else q).one()


def load(s: Session, settings: Settings) -> AiConfig:
    r = row(s)
    keys: dict[ProviderId, str] = {}
    secret = settings.secret_key.get_secret_value() if settings.secret_key else ""
    info: dict[ProviderId, KeyInfo] = {}
    for pid, p in PROVIDERS.items():
        if env := getattr(settings, p.key_setting):
            keys[pid], info[pid] = env.get_secret_value(), KeyInfo("env", "")
    for k in s.scalars(select(AiKey)):
        pid: ProviderId = k.provider  # pyright: ignore[reportAssignmentType]  # DB 검사 규칙이 지킨다
        try:
            keys[pid] = crypto.open_(secret, pid, k.sealed)
            info[pid] = KeyInfo("saved", k.hint)
        except crypto.CannotOpen:
            log.error("saved %s key cannot be opened: MEMORY_SECRET_KEY changed?", pid)
            keys.pop(pid, None)  # 환경 변수 키로 몰래 바꿔 쓰지 않는다
            info[pid] = KeyInfo("saved", k.hint, broken=True)
    if r.llm_provider:
        llm = LlmChoice(r.llm_provider, r.extract_model or "", r.dream_provider or r.llm_provider, r.dream_model or "")  # pyright: ignore[reportArgumentType]
    else:
        llm = LlmChoice("anthropic", settings.extract_model, "anthropic", settings.dream_model) if settings.anthropic_api_key else None
    if r.embed_provider:
        embed = EmbedChoice(r.embed_provider, r.embed_model or "")  # pyright: ignore[reportArgumentType]
    else:
        embed = EmbedChoice("voyage", settings.embed_model) if settings.voyage_api_key else None
    nxt = EmbedChoice(r.next_embed_provider, r.next_embed_model or "") if r.next_embed_provider else None  # pyright: ignore[reportArgumentType]
    rerank = next((RerankChoice(pid, settings.rerank_model) for pid, p in PROVIDERS.items() if p.reranker and pid in keys), None)
    return AiConfig(r.version, llm, embed, nxt, rerank, info, keys)
