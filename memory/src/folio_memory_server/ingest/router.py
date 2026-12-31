"""받기: 세션 원문 줄, 에피소드 쓰기 (덧붙이기만), 에피소드 읽기 (웹 화면, CONTRACTS §3)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from folio_memory.redaction import redact
from folio_memory_server.admin.auth import Principal
from folio_memory_server.db.models import Episode, RawLine
from folio_memory_server.extract import service as extract
from folio_memory_server.ingest import episodes
from folio_memory_server.ingest.schemas import EpisodeIn, LinesIn
from folio_memory_server.pages.profile import ProfileError, check
from folio_memory_server.shared.deps import principal, resolve
from folio_memory_server.shared.state import A
from folio_memory_server.worker import queue as jobs

router = APIRouter()


def _tags(p: Principal, tool: str | None) -> tuple[str | None, str | None]:
    """기억의 꼬리표 (agent, tool). agent는 server가 정한 에이전트 이름, tool은 본문의 agent(도구 이름). 에이전트 이름이 없으면 도구 이름이 agent도 된다."""
    tool = (tool or "").strip() or None
    return p.agent or tool, tool


@router.post("/api/sessions/{session_id}/lines")
def add_lines(session_id: str, body: LinesIn, p: Principal = Depends(principal)):
    prof = resolve(p, body.profile, body.repo)
    agent, tool = _tags(p, body.agent)
    rows = [
        dict(
            account=p.account,
            profile=prof,
            key_id=p.key_id,
            agent=agent,
            tool=tool,
            repo=body.repo,
            session_id=session_id,
            line_uuid=line.uuid,
            role=line.role,
            text=redact(line.text),
            ts=line.ts,
        )
        for line in body.lines
    ]
    with A().db.tx() as s:
        n = 0
        if rows:
            # 같은 (계정, 세션, 줄 uuid)는 한 번만. 들어간 줄만 id가 돌아온다.
            n = len(s.execute(insert(RawLine).values(rows).on_conflict_do_nothing().returning(RawLine.id)).all())
        if n or body.flush:
            extract.reserve(s, A().settings, p.account, session_id, flush=body.flush)
    return {"inserted": n, "duplicates": len(body.lines) - n, "profile": prof}


@router.post("/api/memory/episodes")
def add_episode(e: EpisodeIn, p: Principal = Depends(principal)):
    if e.kind not in ("event", "note", "legacy"):
        raise HTTPException(
            422,
            "kind는 event, note, legacy 가운데 하나입니다. legacy로 옮겨 넣은 기억은 검색은 되지만 드림과 하루 정리에 들어가지 않습니다",
        )
    prof = resolve(p, e.profile, e.repo)
    agent, tool = _tags(p, e.agent)
    eid, created = episodes.add_episode(
        A(),
        account=p.account,
        profile=prof,
        kind=e.kind,
        body=redact(e.body),
        idempotency_key=e.idempotency_key,
        key_id=p.key_id,
        agent=agent,
        tool=tool,
        repo=e.repo,
        session_id=e.session_id,
        occurred_at=e.occurred_at,
        origin=e.origin,
    )
    if created and e.kind == "event":
        with A().db.tx() as s:
            # 대화 노트를 기다리는 드림이 이미 걸려 있으면 앞당긴다
            jobs.enqueue(
                s, p.account, "dream", {"profile": prof}, f"dream:{p.account}:{prof}", A().settings.dream_delay_seconds, pull_earlier=True
            )
    return {"id": eid, "created": created, "profile": prof}


# ── 읽기 (웹 화면) ──

LIST_COLS = (Episode.id, Episode.profile, Episode.kind, Episode.body, Episode.repo, Episode.agent, Episode.tool, Episode.session_id)


def _profile_filter(p: Principal, requested: str | None) -> str | None:
    """잠긴 키는 자기 profile만. 잠기지 않았으면 요청 profile(없으면 전부)."""
    if requested:
        try:
            check(requested)
        except ProfileError as e:
            raise HTTPException(422, str(e)) from e
    if p.profile:
        if requested and requested != p.profile:
            raise HTTPException(403, "profile locked")
        return p.profile
    return requested


def _row(r) -> dict:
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


@router.get("/api/memory/episodes")
def list_episodes(
    profile: str | None = None,
    kind: Literal["note", "event", "legacy"] | None = None,
    q: str | None = Query(None, max_length=200),
    before_id: int | None = Query(None, ge=1),
    limit: int = Query(50, ge=1, le=200),
    p: Principal = Depends(principal),
):
    """최신순 (id 내림차순) 키셋 페이지. 다음 쪽은 next_before_id로."""
    prof = _profile_filter(p, profile)
    stmt = select(*LIST_COLS, Episode.received_at).where(Episode.account == p.account)
    if prof:
        stmt = stmt.where(Episode.profile == prof)
    if kind:
        stmt = stmt.where(Episode.kind == kind)
    if q and q.strip():
        # 대소문자를 가리지 않게 양쪽을 DB의 lower()로 맞춘다 (pg_bigm GIN 색인 memory_episodes_body_lower_bigm)
        stmt = stmt.where(func.lower(Episode.body).like(func.likequery(func.lower(q.strip()))))
    if before_id is not None:
        stmt = stmt.where(Episode.id < before_id)
    with A().db.tx() as s:
        if q and q.strip():
            # 드라이버가 같은 문장을 준비(prepare)해 두면 Postgres가 값과 상관없는 일반 계획으로 굳힌다.
            # 흔한 낱말에 맞춘 계획(id 역순 훑기)이 드문 낱말에도 쓰이면 표 전체를 훑는다 → 값마다 계획.
            s.execute(text("set local plan_cache_mode = force_custom_plan"))
        rows = s.execute(stmt.order_by(Episode.id.desc()).limit(limit + 1)).all()
    more = len(rows) > limit
    rows = rows[:limit]
    return {"episodes": [_row(r) for r in rows], "next_before_id": rows[-1].id if more else None}


@router.get("/api/memory/episodes/{episode_id:int}")
def get_episode(episode_id: int, p: Principal = Depends(principal)):
    with A().db.tx() as s:
        r = s.execute(
            select(*LIST_COLS, Episode.received_at, Episode.occurred_at, Episode.redacted_at).where(
                Episode.id == episode_id, Episode.account == p.account
            )
        ).first()
    if r is None or (p.profile and r.profile != p.profile):
        raise HTTPException(404, "episode not found")
    return {**_row(r), "occurred_at": r.occurred_at, "redacted": r.redacted_at is not None}
