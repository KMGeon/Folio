"""실행 묶음(설정 + DB + 바깥 모델). API·작업자·CLI가 같은 방법으로 만든다."""

from __future__ import annotations

from dataclasses import dataclass

from . import config
from .db.pool import Database
from .providers.base import Embedder, Reranker
from .providers.fake import FakeEmbedder, NoopReranker
from .providers.llm.base import LLM
from .providers.llm.fake import FakeLLM
from .providers.voyage import VoyageEmbedder, VoyageReranker


@dataclass
class App:
    settings: config.Settings
    db: Database
    embedder: Embedder
    reranker: Reranker
    llm: LLM

    def close(self) -> None:
        self.db.close()


def build(settings: config.Settings | None = None, open_db: bool = True) -> App:
    s = settings or config.load()
    db = Database(s.database_url, schema=s.db_schema)
    if open_db:
        db.open()
    if s.fake_models:
        return App(s, db, FakeEmbedder(), NoopReranker(), FakeLLM())
    if not s.voyage_api_key:
        raise RuntimeError("VOYAGE_API_KEY missing (or set MEMORY_FAKE_MODELS=1)")
    llm: LLM
    if s.anthropic_api_key:
        from .providers.llm.anthropic import AnthropicLLM

        llm = AnthropicLLM(s.anthropic_api_key, s.extract_model, s.dream_model)
    else:
        llm = FakeLLM()
    return App(
        s, db, VoyageEmbedder(s.voyage_api_key, s.embed_model), VoyageReranker(s.voyage_api_key, s.rerank_model, s.rerank_timeout), llm
    )
