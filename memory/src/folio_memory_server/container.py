"""실행 묶음(설정 + DB + 바깥 모델). API·작업자·CLI가 같은 방법으로 만든다."""

from __future__ import annotations

from . import config
from .ai import config as ai_config
from .ai.runtime import build_models
from .db.pool import Database
from .providers.fake import FakeEmbedder, NoopReranker
from .providers.llm.fake import FakeLLM
from .providers.missing import MissingEmbedder, MissingLLM
from .shared.app import App


def build(settings: config.Settings | None = None, open_db: bool = True) -> App:
    """AI 설정이 없어도 만들어진다: 대화를 받아 쌓고, 검색은 낱말로만, 정리는 설정될 때까지 기다린다."""
    s = settings or config.load()
    db = Database(s.database_url.get_secret_value(), schema=s.db_schema)
    if open_db:
        db.open()
    if s.fake_models:
        return App(s, db, FakeEmbedder(), NoopReranker(), FakeLLM())
    if not open_db:
        return App(s, db, MissingEmbedder(), NoopReranker(), MissingLLM())
    with db.tx() as conn:
        cfg = ai_config.load(conn, s)
    return App(s, db, *build_models(s, cfg), ai_version=cfg.version)
