"""추출: 조용해진 세션의 원문 줄 → 노트 에피소드."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.admin import metering
from folio_memory_server.db.models import RawLine, SessionExtract
from folio_memory_server.ingest import episodes
from folio_memory_server.providers.base import OutputTruncated
from folio_memory_server.providers.llm.schemas import ExtractedNote
from folio_memory_server.worker import queue as jobs

BATCH = 300


def enqueue_due(app) -> int:
    """마지막 줄 이후 quiet 초가 지났고 아직 안 뽑은 줄이 있는 세션에 extract 작업을 건다."""
    L, X = RawLine, SessionExtract
    quiet = timedelta(seconds=app.settings.extract_quiet_seconds)
    with app.db.tx() as s:
        rows = s.execute(
            select(L.account, L.session_id)
            .outerjoin(X, and_(X.account == L.account, X.session_id == L.session_id))
            .group_by(L.account, L.session_id, X.through_line_id)
            .having(func.max(L.id) > func.coalesce(X.through_line_id, 0), func.max(L.received_at) < func.now() - quiet)
        ).all()
        for account, session_id in rows:
            jobs.enqueue(s, account, "extract", {"session_id": session_id}, f"extract:{account}:{session_id}")
    return len(rows)


def _notes(app, lines: list[dict], repo: str | None, today: str, account: str, profile: str, job_id: int | None) -> list[ExtractedNote]:
    """줄 묶음에서 노트를 뽑는다. 답이 출력 한도에서 잘리면 묶음을 반으로 나눠 다시 뽑는다."""
    try:
        out, usage = app.llm.extract(lines, repo, today)
    except OutputTruncated as e:
        with app.db.tx() as s:
            metering.record_usage(s, e.usage, account, profile, job_id)
        if len(lines) == 1:
            raise
        mid = len(lines) // 2
        return [n for part in (lines[:mid], lines[mid:]) for n in _notes(app, part, repo, today, account, profile, job_id)]
    with app.db.tx() as s:
        metering.record_usage(s, usage, account, profile, job_id)
    return out.notes


def _new_notes(
    notes: list[ExtractedNote], group: list[dict], session_id: str, profile: str, repo: str | None
) -> tuple[list[episodes.NewEpisode], int]:
    """모델이 낸 노트 → 저장할 노트와, 근거 줄이 없거나 본문이 비어 버린 수.

    키는 note:{세션}:{첫 줄}이고, 같은 첫 줄의 둘째 노트부터 :{순번}을 붙인다 (모델이 낸 순서, 1부터).
    순번이 없으면 한 줄에서 나온 사실 여럿이 같은 키가 되어 하나만 남는다. 첫째의 키는 예전과 같아서, 예전에 저장된 노트를 다시 만들지 않는다.
    글이 완전히 같은 노트는 모델이 되풀이한 것이라 하나만 남기고 순번도 쓰지 않는다.
    """
    by_uuid = {x["line_uuid"]: x for x in group}
    seen: set[str] = set()
    nth: dict[str, int] = {}
    out: list[episodes.NewEpisode] = []
    dropped = 0
    for note in notes:
        body = note.body.strip()
        uuids = sorted((u for u in note.line_uuids if u in by_uuid), key=lambda u: by_uuid[u]["id"])
        if not uuids or not body:
            dropped += 1
            continue
        if body in seen:
            continue
        seen.add(body)
        first = by_uuid[uuids[0]]
        n = nth.get(uuids[0], 0)
        nth[uuids[0]] = n + 1
        out.append(
            episodes.NewEpisode(
                profile=profile,
                kind="note",
                body=body,
                idempotency_key=f"note:{session_id}:{uuids[0]}" + (f":{n}" if n else ""),
                key_id=first["key_id"] and str(first["key_id"]),
                agent=first["agent"],
                repo=first["repo"] or repo,
                session_id=session_id,
                line_uuids=uuids,
                occurred_at=first["ts"],
            )
        )
    return out, dropped


def _advance(s: Session, account: str, session_id: str, last: dict) -> None:
    """진행 위치를 묶음의 마지막 줄까지 올린다."""
    stmt = insert(SessionExtract).values(
        account=account, session_id=session_id, profile=last["profile"], through_line_id=last["id"], extracted_at=func.now()
    )
    s.execute(
        stmt.on_conflict_do_update(
            index_elements=[SessionExtract.account, SessionExtract.session_id],
            set_={
                "through_line_id": func.greatest(SessionExtract.through_line_id, stmt.excluded.through_line_id),
                "extracted_at": func.now(),
            },
        )
    )


def run(app, account: str, session_id: str, job_id: int | None = None) -> dict:
    made = skipped = 0
    profiles: set[str] = set()
    L = RawLine
    while True:
        with app.db.tx() as s:
            through = (
                s.scalar(
                    select(SessionExtract.through_line_id).where(SessionExtract.account == account, SessionExtract.session_id == session_id)
                )
                or 0
            )
            lines = [
                dict(r)
                for r in s.execute(
                    select(L.id, L.profile, L.repo, L.agent, L.key_id, L.line_uuid, L.role, L.text, L.ts)
                    .where(L.account == account, L.session_id == session_id, L.id > through, L.redacted_at.is_(None))
                    .order_by(L.id)
                    .limit(BATCH)
                ).mappings()
            ]
        if not lines:
            break
        today = datetime.now(UTC).date().isoformat()
        groups: dict[str, list[dict]] = {}
        for line in lines:
            groups.setdefault(line["profile"], []).append(line)
        new: list[episodes.NewEpisode] = []
        for profile, group in groups.items():
            repo = next((x["repo"] for x in reversed(group) if x["repo"]), None)
            notes = _notes(app, group, repo, today, account, profile, job_id)
            kept, dropped = _new_notes(notes, group, session_id, profile, repo)
            new += kept
            skipped += dropped
            profiles.add(profile)
        # 임베딩을 먼저 받고 묶음의 노트·조각·진행 위치를 한 트랜잭션에 쓴다. 도중에 실패하면 아무것도 남지 않으므로
        # 다시 뽑은 답이 사실을 다르게 묶어도 두 번 저장되지 않는다.
        embedded = episodes.embed_episodes(app, account, new, job_id)
        with app.db.tx() as s:
            # 진행 위치를 먼저 올려 그 행을 잡는다. 두 작업자가 같은 세션을 함께 뽑아도 노트 쓰기가 차례로 돌아,
            # 서로 기다리다 멈추는 일(교착)이 없다.
            _advance(s, account, session_id, lines[-1])
            created = episodes.write_episodes(s, account, embedded, app.embedder.model)
        made += created
        skipped += len(new) - created  # 이미 저장돼 있던 키
    with app.db.tx() as s:
        for p in profiles:
            jobs.enqueue(s, account, "dream", {"profile": p}, f"dream:{account}:{p}", app.settings.dream_delay_seconds)
    return {"notes": made, "skipped": skipped, "profiles": sorted(profiles)}
