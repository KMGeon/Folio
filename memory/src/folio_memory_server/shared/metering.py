"""바깥 모델 사용량 기록과, 기록을 남기는 임베딩 호출."""

from __future__ import annotations

from sqlalchemy import insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import UsageRow
from folio_memory_server.providers.base import Embedder, Usage
from folio_memory_server.shared.app import App


def record_usage(s: Session, u: Usage | None, account: str | None, profile: str | None, job_id: int | None = None) -> None:
    if u is None:
        return
    s.execute(
        insert(UsageRow).values(
            account=account,
            profile=profile,
            provider=u.provider,
            model=u.model,
            purpose=u.purpose,
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            cache_read_tokens=u.cache_read_tokens,
            cache_write_tokens=u.cache_write_tokens,
            rate_limited=u.rate_limited,
            latency_ms=u.latency_ms,
            job_id=job_id,
        )
    )


def embed(
    app: App, texts: list[str], input_type: str, account: str | None, profile: str | None, job_id: int | None = None
) -> list[list[float]]:
    if not texts:
        return []
    return embed_with(app, app.embedder, texts, input_type, account, profile, job_id)


def embed_with(
    app: App, embedder: Embedder, texts: list[str], input_type: str, account: str | None, profile: str | None, job_id: int | None = None
) -> list[list[float]]:
    """지금 쓰는 것이 아닌 모델로 (검색용 모델을 바꿀 때)."""
    vecs, usage = embedder.embed(texts, input_type)
    with app.db.tx() as s:
        record_usage(s, usage, account, profile, job_id)
    return vecs
