"""AI 설정 → 실제 모델. 설정이 바뀌면 다시 켜지 않아도 몇 초 안에 새 모델로 갈아 끼운다.

한 요청·한 작업은 시작할 때 받은 묶음(App)을 끝까지 쓴다. 도중에 모델이 바뀌면 벡터와 모델 이름이 어긋난다.
"""

from __future__ import annotations

import dataclasses
import threading
import time
from typing import TYPE_CHECKING

from sqlalchemy import select

from folio_memory_server.ai import config
from folio_memory_server.config import Settings
from folio_memory_server.db.models import AiSettings
from folio_memory_server.providers.base import Embedder, NotConfigured, Reranker
from folio_memory_server.providers.fake import NoopReranker
from folio_memory_server.providers.llm.base import LLM
from folio_memory_server.providers.registry import PROVIDERS, build_llm

if TYPE_CHECKING:
    from folio_memory_server.container import App

RECHECK_SECONDS = 5.0


class MissingLLM:
    """정리용 모델이 없다. 가짜로 대신하지 않는다: 한 번 잘못 뽑은 노트는 나중에 키를 넣어도 다시 뽑지 않는다."""

    extract_model = dream_model = ""

    def _stop(self, *_a, **_kw):
        raise NotConfigured("정리용 AI가 설정되지 않았습니다. 관리자가 설정 화면에서 회사와 모델을 골라야 합니다")

    extract = dream = review = seed_profile = standup = _stop


class MissingEmbedder:
    model = ""

    def embed(self, texts, input_type):
        raise NotConfigured("검색용 AI가 설정되지 않았습니다. 관리자가 설정 화면에서 회사와 모델을 골라야 합니다")


def build_embedder(cfg: config.AiConfig, choice: config.EmbedChoice | None) -> Embedder:
    make = PROVIDERS[choice.provider].embedder if choice else None
    if choice is None or make is None or choice.provider not in cfg.keys:
        return MissingEmbedder()
    return make(cfg.keys[choice.provider], choice.model)


def build_reranker(s: Settings, cfg: config.AiConfig) -> Reranker:
    """순위 다시 매기기: 할 수 있는 회사의 키가 있으면 쓴다. 없으면 검색이 처음 순위를 그대로 쓴다."""
    for pid, p in PROVIDERS.items():
        if p.reranker and pid in cfg.keys:
            return p.reranker(cfg.keys[pid], s.rerank_model, s.rerank_timeout)
    return NoopReranker()


def build_models(s: Settings, cfg: config.AiConfig) -> tuple[Embedder, Reranker, LLM]:
    llm: LLM = MissingLLM()
    if cfg.llm and all(PROVIDERS[p].llm and p in cfg.keys for p in (cfg.llm.provider, cfg.llm.dream_provider)):
        llm = build_llm(cfg.keys, cfg.llm)
        llm.language = s.language
    return build_embedder(cfg, cfg.embed), build_reranker(s, cfg), llm


class Runtime:
    """지금 묶음을 들고 있다가, 설정 판(version)이 바뀌면 새 묶음을 만든다."""

    def __init__(self, app: App, recheck: float = RECHECK_SECONDS):
        self._app = app
        self._recheck = recheck
        self._checked = time.monotonic()
        self._lock = threading.Lock()

    def current(self, force: bool = False) -> App:
        app = self._app
        if app.settings.fake_models or (not force and time.monotonic() - self._checked < self._recheck):
            return app
        with self._lock:
            app = self._app
            with app.db.tx() as s:
                if s.scalar(select(AiSettings.version)) != app.ai_version:
                    cfg = config.load(s, app.settings)
                    embedder, reranker, llm = build_models(app.settings, cfg)
                    app = dataclasses.replace(app, embedder=embedder, reranker=reranker, llm=llm, ai_version=cfg.version)
            self._app, self._checked = app, time.monotonic()
            return app
