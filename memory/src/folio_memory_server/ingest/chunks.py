"""색인 조각: 나누기·페이지 조각 글·조각 쓰기. 색인은 언제든 다시 만들 수 있는 파생 데이터다."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Chunk, Page

CHUNK_CHARS = 1200


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def chunk_text(text: str, size: int = CHUNK_CHARS) -> list[str]:
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    parts, buf = [], ""
    for para in re.split(r"\n(?=\S)", text):
        while len(para) > size:
            if buf:
                parts.append(buf)
                buf = ""
            parts.append(para[:size])
            para = para[size:]
        if len(buf) + len(para) + 1 > size:
            parts.append(buf)
            buf = para
        else:
            buf = f"{buf}\n{para}" if buf else para
    if buf:
        parts.append(buf)
    return [p.strip() for p in parts if p.strip()]


def page_chunk_texts(page: Page | dict) -> list[str]:
    """페이지(모델 또는 dict) → 조각 글. 조각마다 [type/slug] 제목·요약을 머리에 붙인다."""
    g = (lambda k: page[k]) if isinstance(page, dict) else (lambda k: getattr(page, k))
    head = f"[{g('type')}/{g('slug')}] {g('title')}\n{g('summary')}"
    return [f"{head}\n\n{part}" for part in chunk_text(g("current"))] or [head]


def insert_chunks(
    s: Session,
    *,
    account: str,
    profile: str | None,
    source_type: str,
    source_id: int,
    texts: list[str],
    vectors: list[list[float]],
    model: str,
    agent: str | None = None,
    repo: str | None = None,
    occurred_at: datetime | None = None,
) -> None:
    """원본 하나의 조각을 통째로 바꾼다 (지우고 다시 넣음)."""
    s.execute(delete(Chunk).where(Chunk.source_type == source_type, Chunk.source_id == source_id))
    rows = [
        dict(
            account=account,
            profile=profile,
            source_type=source_type,
            source_id=source_id,
            chunk_index=i,
            text=t,
            content_hash=sha(t),
            embedding=list(v),
            embed_model=model,
            agent=agent,
            repo=repo,
            occurred_at=occurred_at,
        )
        for i, (t, v) in enumerate(zip(texts, vectors, strict=False))
    ]
    if rows:
        s.execute(insert(Chunk), rows)
