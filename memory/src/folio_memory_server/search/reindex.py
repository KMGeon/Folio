"""색인 전체 다시 만들기 (색인은 파생 데이터)."""

from __future__ import annotations

from sqlalchemy import delete, select

from folio_memory_server.db.models import Chunk, Episode, Page
from folio_memory_server.ingest import chunks
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App


def reindex(app: App, account: str) -> dict:
    with app.db.tx() as s:
        pages = s.scalars(select(Page).where(Page.account == account, Page.status != "merged")).all()
        eps = s.scalars(select(Episode).where(Episode.account == account)).all()
    jobs = [("page", p, chunks.page_chunk_texts(p), p.updated_at, None) for p in pages] + [
        ("episode", e, chunks.chunk_text(e.body), e.occurred_at, e.agent) for e in eps
    ]
    flat = [t for _, _, ts, _, _ in jobs for t in ts]
    vecs: list[list[float]] = []
    for i in range(0, len(flat), 256):
        vecs += metering.embed(app, flat[i : i + 256], "document", account, None)
    with app.db.tx() as s:
        s.execute(delete(Chunk).where(Chunk.account == account))
        k = 0
        for st, src, ts, when, agent in jobs:
            chunks.insert_chunks(
                s,
                account=account,
                profile=src.profile,
                source_type=st,
                source_id=src.id,
                texts=ts,
                vectors=vecs[k : k + len(ts)],
                model=app.embedder.model,
                agent=agent,
                repo=src.repo,
                occurred_at=when,
            )
            k += len(ts)
    return {"pages": len(pages), "episodes": len(eps), "chunks": len(flat)}
