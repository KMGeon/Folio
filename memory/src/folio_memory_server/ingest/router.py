"""받기: 세션 원문 줄, 에피소드 쓰기 (덧붙이기만), 에피소드 읽기 (웹 화면, CONTRACTS §3)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from folio_memory.redaction import redact
from folio_memory_server.ingest import episodes, lines
from folio_memory_server.ingest.schemas import EpisodeIn, LinesIn
from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import principal, resolve
from folio_memory_server.shared.profile import ProfileError, check
from folio_memory_server.shared.state import A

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
    n = lines.add_lines(A(), p.account, session_id, rows, flush=body.flush)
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
        episodes.reserve_dream(A(), p.account, prof)
    return {"id": eid, "created": created, "profile": prof}


# ── 읽기 (웹 화면) ──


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
    rows, before = episodes.list_episodes(A(), p.account, profile=prof, kind=kind, q=q, before_id=before_id, limit=limit)
    return {"episodes": rows, "next_before_id": before}


@router.get("/api/memory/episodes/{episode_id:int}")
def get_episode(episode_id: int, p: Principal = Depends(principal)):
    e = episodes.get_episode(A(), p.account, episode_id)
    if e is None or (p.profile and e["profile"] != p.profile):
        raise HTTPException(404, "episode not found")
    return e
