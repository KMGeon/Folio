"""3계층 에피소드 쓰기 (덧붙이기만)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from folio_memory_server.admin import metering
from folio_memory_server.db.models import Episode
from folio_memory_server.ingest import chunks


def _existing(s, account: str, key: str) -> int | None:
    return s.scalar(select(Episode.id).where(Episode.account == account, Episode.idempotency_key == key))


def add_episode(
    app,
    *,
    account: str,
    profile: str,
    kind: str,
    body: str,
    idempotency_key: str,
    key_id: str | None = None,
    agent: str | None = None,
    repo: str | None = None,
    session_id: str | None = None,
    line_uuids: list[str] | None = None,
    occurred_at: datetime | None = None,
    job_id=None,
) -> tuple[int, bool]:
    """임베딩을 먼저 받고, 에피소드와 조각을 한 트랜잭션에 쓴다. (id, 새로 만듦?)"""
    body = body.strip()
    if not body:
        raise ValueError("empty body")
    with app.db.tx() as s:
        found = _existing(s, account, idempotency_key)
    if found is not None:
        return found, False
    texts = chunks.chunk_text(body)
    vecs = metering.embed(app, texts, "document", account, profile, job_id)
    with app.db.tx() as s:
        new_id = s.scalar(
            insert(Episode)
            .values(
                account=account,
                profile=profile,
                key_id=key_id,
                agent=agent,
                repo=repo,
                kind=kind,
                body=body,
                session_id=session_id,
                source_line_uuids=line_uuids or [],
                idempotency_key=idempotency_key,
                content_hash=chunks.sha(body),
                occurred_at=occurred_at,
            )
            .on_conflict_do_nothing(index_elements=[Episode.account, Episode.idempotency_key])
            .returning(Episode.id)
        )
        if new_id is None:
            return _existing(s, account, idempotency_key) or 0, False
        chunks.insert_chunks(
            s,
            account=account,
            profile=profile,
            source_type="episode",
            source_id=new_id,
            texts=texts,
            vectors=vecs,
            model=app.embedder.model,
            agent=agent,
            repo=repo,
            occurred_at=occurred_at,
        )
    return new_id, True
