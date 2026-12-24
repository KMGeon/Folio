"""추출: 조용해진 세션의 원문 줄 → 노트 에피소드."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert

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
        for profile, group in groups.items():
            repo = next((x["repo"] for x in reversed(group) if x["repo"]), None)
            notes = _notes(app, group, repo, today, account, profile, job_id)
            by_uuid = {x["line_uuid"]: x for x in group}
            for note in notes:
                uuids = [u for u in note.line_uuids if u in by_uuid]
                if not uuids or not note.body.strip():
                    skipped += 1
                    continue
                uuids.sort(key=lambda u: by_uuid[u]["id"])
                first = by_uuid[uuids[0]]
                _, created = episodes.add_episode(
                    app,
                    account=account,
                    profile=profile,
                    kind="note",
                    body=note.body,
                    idempotency_key=f"note:{session_id}:{uuids[0]}",
                    key_id=first["key_id"] and str(first["key_id"]),
                    agent=first["agent"],
                    repo=first["repo"] or repo,
                    session_id=session_id,
                    line_uuids=uuids,
                    occurred_at=first["ts"],
                    job_id=job_id,
                )
                made += created
                skipped += not created
            profiles.add(profile)
        with app.db.tx() as s:
            stmt = insert(SessionExtract).values(
                account=account,
                session_id=session_id,
                profile=lines[-1]["profile"],
                through_line_id=lines[-1]["id"],
                extracted_at=func.now(),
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
    with app.db.tx() as s:
        for p in profiles:
            jobs.enqueue(s, account, "dream", {"profile": p}, f"dream:{account}:{p}", app.settings.dream_delay_seconds)
    return {"notes": made, "skipped": skipped, "profiles": sorted(profiles)}
