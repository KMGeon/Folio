"""에피소드 쓰기 (덧붙이기만)와 읽기 (웹 화면)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import Row, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Episode
from folio_memory_server.ingest import chunks
from folio_memory_server.shared import metering
from folio_memory_server.shared import queue as jobs
from folio_memory_server.shared.app import App


@dataclass
class NewEpisode:
    """아직 쓰지 않은 에피소드 하나. body는 앞뒤 공백을 뗀, 비어 있지 않은 글이다."""

    profile: str
    kind: str
    body: str
    idempotency_key: str
    key_id: str | None = None
    agent: str | None = None
    tool: str | None = None  # 에이전트가 돈 프로그램
    repo: str | None = None
    session_id: str | None = None
    line_uuids: list[str] = field(default_factory=list)
    occurred_at: datetime | None = None
    origin: str | None = None  # user · inferred · automation. 모르면 비운다


# 임베딩까지 받아 둔 에피소드: (에피소드, 조각 글, 조각 벡터)
Embedded = tuple[NewEpisode, list[str], list[list[float]]]


def _existing(s: Session, account: str, key: str) -> int | None:
    return s.scalar(select(Episode.id).where(Episode.account == account, Episode.idempotency_key == key))


def _insert(s: Session, account: str, e: NewEpisode, texts: list[str], vectors: list[list[float]], model: str) -> int | None:
    """에피소드와 조각을 쓴다. 같은 키가 이미 있으면 아무것도 쓰지 않고 None."""
    new_id = s.scalar(
        insert(Episode)
        .values(
            account=account,
            profile=e.profile,
            key_id=e.key_id,
            agent=e.agent,
            tool=e.tool,
            repo=e.repo,
            kind=e.kind,
            origin=e.origin,
            body=e.body,
            session_id=e.session_id,
            source_line_uuids=e.line_uuids,
            idempotency_key=e.idempotency_key,
            content_hash=chunks.sha(e.body),
            occurred_at=e.occurred_at,
        )
        .on_conflict_do_nothing(index_elements=[Episode.account, Episode.idempotency_key])
        .returning(Episode.id)
    )
    if new_id is not None:
        chunks.insert_chunks(
            s,
            account=account,
            profile=e.profile,
            source_type="episode",
            source_id=new_id,
            texts=texts,
            vectors=vectors,
            model=model,
            agent=e.agent,
            repo=e.repo,
            occurred_at=e.occurred_at,
        )
    return new_id


def add_episode(
    app: App,
    *,
    account: str,
    profile: str,
    kind: str,
    body: str,
    idempotency_key: str,
    key_id: str | None = None,
    agent: str | None = None,
    tool: str | None = None,
    repo: str | None = None,
    session_id: str | None = None,
    line_uuids: list[str] | None = None,
    occurred_at: datetime | None = None,
    origin: str | None = None,
    job_id: int | None = None,
) -> tuple[int, bool]:
    """임베딩을 먼저 받고, 에피소드와 조각을 한 트랜잭션에 쓴다. (id, 새로 만듦?)"""
    body = body.strip()
    if not body:
        raise ValueError("empty body")
    with app.db.tx() as s:
        found = _existing(s, account, idempotency_key)
    if found is not None:
        return found, False
    new = NewEpisode(
        profile=profile,
        kind=kind,
        body=body,
        idempotency_key=idempotency_key,
        key_id=key_id,
        agent=agent,
        tool=tool,
        repo=repo,
        session_id=session_id,
        line_uuids=line_uuids or [],
        occurred_at=occurred_at,
        origin=origin,
    )
    texts = chunks.chunk_text(body)
    vecs = metering.embed(app, texts, "document", account, profile, job_id)
    with app.db.tx() as s:
        new_id = _insert(s, account, new, texts, vecs, app.embedder.model)
        if new_id is None:
            return _existing(s, account, idempotency_key) or 0, False
    return new_id, True


def embed_episodes(app: App, account: str, items: list[NewEpisode], job_id: int | None = None) -> list[Embedded]:
    """아직 없는 키의 에피소드만 골라 임베딩을 받는다. DB에는 쓰지 않으므로 여기서 실패하면 남는 것이 없다."""
    if not items:
        return []
    keys = [e.idempotency_key for e in items]
    with app.db.tx() as s:
        have = set(s.scalars(select(Episode.idempotency_key).where(Episode.account == account, Episode.idempotency_key.in_(keys))))
    todo = [e for e in items if e.idempotency_key not in have]
    out: list[Embedded] = []
    for profile in dict.fromkeys(e.profile for e in todo):  # 칸마다 한 번 불러 사용량이 칸별로 남게 한다
        group = [e for e in todo if e.profile == profile]
        texts = [chunks.chunk_text(e.body) for e in group]
        vecs = metering.embed(app, [t for ts in texts for t in ts], "document", account, profile, job_id)
        k = 0
        for e, ts in zip(group, texts, strict=True):
            out.append((e, ts, vecs[k : k + len(ts)]))
            k += len(ts)
    return out


def write_episodes(s: Session, account: str, items: list[Embedded], model: str) -> int:
    """임베딩을 받아 둔 에피소드와 조각을 부르는 쪽의 트랜잭션에 쓴다. 새로 만든 수를 돌려준다.

    부르는 쪽이 같은 트랜잭션에 다른 기록(추출의 진행 위치)을 함께 써서, 모두 쓰이거나 아무것도 쓰이지 않게 한다.
    """
    return sum(_insert(s, account, e, texts, vectors, model) is not None for e, texts, vectors in items)


def reserve_dream(app: App, account: str, profile: str) -> None:
    """방금 온 메모('기억해')를 정리할 드림을 건다. 대화 노트를 기다리는 드림이 이미 걸려 있으면 앞당긴다."""
    with app.db.tx() as s:
        jobs.enqueue(
            s, account, "dream", {"profile": profile}, f"dream:{account}:{profile}", app.settings.dream_delay_seconds, pull_earlier=True
        )


# ── 읽기 (웹 화면) ──

LIST_COLS = (Episode.id, Episode.profile, Episode.kind, Episode.body, Episode.repo, Episode.agent, Episode.tool, Episode.session_id)


def _row(r: Row) -> dict:
    return {
        "id": r.id,
        "profile": r.profile,
        "kind": r.kind,
        "body": r.body,
        "repo": r.repo,
        "agent": r.agent,
        "tool": r.tool,
        "source": r.session_id,
        "created_at": r.received_at,
    }


def list_episodes(
    app: App, account: str, *, profile: str | None, kind: str | None, q: str | None, before_id: int | None, limit: int
) -> tuple[list[dict], int | None]:
    """최신순 (id 내림차순) 한 쪽과, 다음 쪽이 있으면 그 before_id."""
    stmt = select(*LIST_COLS, Episode.received_at).where(Episode.account == account)
    if profile:
        stmt = stmt.where(Episode.profile == profile)
    if kind:
        stmt = stmt.where(Episode.kind == kind)
    if q and q.strip():
        # 대소문자를 가리지 않게 양쪽을 DB의 lower()로 맞춘다 (pg_bigm GIN 색인 memory_episodes_body_lower_bigm)
        stmt = stmt.where(func.lower(Episode.body).like(func.likequery(func.lower(q.strip()))))
    if before_id is not None:
        stmt = stmt.where(Episode.id < before_id)
    with app.db.tx() as s:
        if q and q.strip():
            # 드라이버가 같은 문장을 준비(prepare)해 두면 Postgres가 값과 상관없는 일반 계획으로 굳힌다.
            # 흔한 낱말에 맞춘 계획(id 역순 훑기)이 드문 낱말에도 쓰이면 표 전체를 훑는다 → 값마다 계획.
            s.execute(text("set local plan_cache_mode = force_custom_plan"))
        rows = s.execute(stmt.order_by(Episode.id.desc()).limit(limit + 1)).all()
    more = len(rows) > limit
    rows = rows[:limit]
    return [_row(r) for r in rows], rows[-1].id if more else None


def get_episode(app: App, account: str, episode_id: int) -> dict | None:
    with app.db.tx() as s:
        r = s.execute(
            select(*LIST_COLS, Episode.received_at, Episode.occurred_at, Episode.redacted_at).where(
                Episode.id == episode_id, Episode.account == account
            )
        ).first()
    return None if r is None else {**_row(r), "occurred_at": r.occurred_at, "redacted": r.redacted_at is not None}
