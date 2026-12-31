"""검색용 모델 바꾸기: 옛 색인으로 검색을 계속하면서 새 벡터를 옆 칸에 채우고, 다 차면 한 번에 바꾼다."""

from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.orm import Session

from folio_memory_server.ai import config
from folio_memory_server.ai.runtime import build_embedder
from folio_memory_server.db.models import Chunk
from folio_memory_server.db.pool import affected
from folio_memory_server.providers.base import Embedder
from folio_memory_server.shared import metering
from folio_memory_server.shared import queue as jobs
from folio_memory_server.shared.app import App

log = logging.getLogger(__name__)
BATCH = 128
KIND = "switch_index"


def left(label: str):
    """아직 이 모델의 벡터가 없는 조각."""
    return and_(Chunk.embed_model != label, or_(Chunk.embed_model_next.is_(None), Chunk.embed_model_next != label))


def enqueue(s: Session, account: str) -> None:
    jobs.enqueue(s, account, KIND, {}, KIND)


def enqueue_due(app: App) -> int:
    """바꾸는 중이거나, 지금 모델과 다른 조각이 남아 있으면(바꾸는 순간 옛 모델로 쓰인 것) 작업을 건다."""
    if app.settings.fake_models:
        return 0
    with app.db.tx() as s:
        cfg = config.load(s, app.settings)
        target = cfg.next_embed or cfg.embed
        if target is None or target.provider not in cfg.keys:
            return 0
        stale = s.scalar(select(select(Chunk.id).where(Chunk.embed_model != target.label).exists()))
        if not stale and cfg.next_embed is None:
            return 0
        enqueue(s, app.settings.default_account)
    return 1


def run(
    app: App, job_id: int | None = None, make: Callable[[config.AiConfig, config.EmbedChoice | None], Embedder] = build_embedder
) -> dict:
    with app.db.tx() as s:
        cfg = config.load(s, app.settings)
    target = cfg.next_embed or cfg.embed
    if target is None:
        return {"embedded": 0}
    embedder, done = make(cfg, target), 0
    while True:
        with app.db.tx() as s:
            rows = s.execute(
                select(Chunk.id, Chunk.content_hash, Chunk.text).where(left(target.label)).order_by(Chunk.id).limit(BATCH)
            ).all()
        if not rows:
            if _swap(app, target):
                return {"embedded": done, "model": target.label}
            if _target(app) != target:
                return {"embedded": done, "stopped": "설정이 바뀌었습니다"}
            continue
        vecs = metering.embed_with(app, embedder, [r.text for r in rows], "document", None, None, job_id)
        with app.db.tx() as s:
            for r, v in zip(rows, vecs, strict=True):
                # 그사이 고쳐진 조각은 지우고 새로 넣으므로 id가 달라진다. 해시까지 같을 때만 쓴다.
                s.execute(
                    update(Chunk)
                    .where(Chunk.id == r.id, Chunk.content_hash == r.content_hash)
                    .values(embedding_next=list(v), embed_model_next=target.label)
                )
        done += len(rows)
        if _target(app) != target:  # 관리자가 도중에 다른 모델을 골랐다
            return {"embedded": done, "stopped": "설정이 바뀌었습니다"}


def _target(app: App) -> config.EmbedChoice | None:
    with app.db.tx() as s:
        cfg = config.load(s, app.settings)
    return cfg.next_embed or cfg.embed


def _swap(app: App, target: config.EmbedChoice) -> bool:
    """모두 찼으면 색인과 설정을 한 트랜잭션에서 바꾼다. 막 새로 쓰인 조각이 있으면 False (다시 채운다)."""
    with app.db.tx() as s:
        r = config.row(s, lock=True)
        cfg = config.load(s, app.settings)
        if (cfg.next_embed or cfg.embed) != target:
            return False
        # 바꾸는 동안 새 조각이 끼어들지 못하게 쓰기만 잠깐 막는다. 읽기(검색)는 계속된다.
        s.execute(text("lock table memory_chunks in share row exclusive mode"))
        if s.scalar(select(func.count()).select_from(Chunk).where(left(target.label))):
            return False
        n = affected(
            s.execute(
                update(Chunk)
                .where(Chunk.embed_model != target.label, Chunk.embed_model_next == target.label)
                .values(embedding=Chunk.embedding_next, embed_model=target.label, embedding_next=None, embed_model_next=None)
            )
        )
        s.execute(update(Chunk).where(Chunk.embed_model_next.is_not(None)).values(embedding_next=None, embed_model_next=None))
        if cfg.next_embed is not None:
            r.embed_provider, r.embed_model = target.provider, target.model
            r.next_embed_provider = r.next_embed_model = None
            r.version += 1
    log.info("search index switched to %s (%s chunks)", target.label, n)
    return True
