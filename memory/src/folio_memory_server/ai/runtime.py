"""AI 설정 → 실제 모델. 설정이 바뀌면 다시 켜지 않아도 몇 초 안에 새 모델로 갈아 끼운다.

한 요청·한 작업은 시작할 때 받은 묶음(App)을 끝까지 쓴다. 도중에 모델이 바뀌면 벡터와 모델 이름이 어긋난다.
"""

from __future__ import annotations

import dataclasses
import threading
import time

import httpx
from sqlalchemy import select

from folio_memory_server.ai import config
from folio_memory_server.config import Settings
from folio_memory_server.db.models import AiSettings
from folio_memory_server.providers.base import Embedder, Reranker
from folio_memory_server.providers.fake import NoopReranker
from folio_memory_server.providers.http import connect
from folio_memory_server.providers.llm.base import LLM
from folio_memory_server.providers.missing import MissingEmbedder, MissingLLM
from folio_memory_server.providers.registry import PROVIDERS, build_llm
from folio_memory_server.shared.app import App

RECHECK_SECONDS = 5.0


def build_embedder(cfg: config.AiConfig, choice: config.EmbedChoice | None, web: httpx.Client | None = None) -> Embedder:
    make = PROVIDERS[choice.provider].embedder if choice else None
    if choice is None or make is None or choice.provider not in cfg.keys:
        return MissingEmbedder()
    return make(cfg.keys[choice.provider], choice.model, web)


def build_reranker(s: Settings, cfg: config.AiConfig, web: httpx.Client | None = None) -> Reranker:
    """순위 다시 매기기. 맡을 회사가 없으면 검색이 처음 순위를 그대로 쓴다."""
    make = PROVIDERS[cfg.rerank.provider].reranker if cfg.rerank else None
    if cfg.rerank is None or make is None:
        return NoopReranker()
    return make(cfg.keys[cfg.rerank.provider], cfg.rerank.model, s.rerank_timeout, web)


def build_models(s: Settings, cfg: config.AiConfig) -> tuple[Embedder, Reranker, LLM]:
    llm: LLM = MissingLLM()
    if cfg.llm and all(PROVIDERS[p].llm and p in cfg.keys for p in (cfg.llm.provider, cfg.llm.dream_provider)):
        llm = build_llm(cfg.keys, cfg.llm)
        llm.language = s.language
    # 찾기 한 번이 두 모델을 이어서 부른다 (질문의 벡터 → 순위 다시 매기기). 같은 회사면 앞의 연결을 그대로 쓴다
    web = connect(20.0)
    return build_embedder(cfg, cfg.embed, web), build_reranker(s, cfg, web), llm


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
