"""추출: 세션의 원문 줄 → 노트 에피소드. 대화가 이어지는 중에도 몇 번 주고받을 때마다 뽑고, 조용해지거나 끝나면 나머지를 뽑는다."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.admin import metering
from folio_memory_server.config import Settings
from folio_memory_server.db.models import Episode, Job, RawLine, SessionExtract
from folio_memory_server.ingest import episodes
from folio_memory_server.providers.base import InputTooLong, OutputTruncated
from folio_memory_server.providers.llm.prompting import context_line, extract_line
from folio_memory_server.providers.llm.schemas import ExtractedNote
from folio_memory_server.worker import queue as jobs

BATCH = 300  # DB에서 한 번에 읽는 줄 수. 이 안에서 글자 예산(extract_input_chars)만큼을 한 묶음으로 삼는다
LONG_CHARS = 40000  # 주고받은 횟수가 모자라도 안 뽑은 글이 이만큼 쌓이면 뽑는다
CONTEXT_LINES = 10  # 함께 주는 앞선 대화의 줄 수
KNOWN_NOTES = 20  # 함께 주는, 이 세션에서 이미 뽑은 노트 수


def _key(account: str, session_id: str) -> str:
    return f"extract:{account}:{session_id}"


def reserve(s: Session, settings: Settings, account: str, session_id: str, flush: bool = False) -> None:
    """줄을 받은 세션의 추출을 예약한다. 충분히 쌓였거나 flush면 지금, 아니면 조용해진 뒤 (줄이 더 오면 미룬다)."""
    L, X = RawLine, SessionExtract
    through = select(X.through_line_id).where(X.account == account, X.session_id == session_id).scalar_subquery()
    waiting, turns, chars = s.execute(
        select(func.count(), func.count().filter(L.role == "user"), func.coalesce(func.sum(func.length(L.text)), 0)).where(
            L.account == account, L.session_id == session_id, L.id > func.coalesce(through, 0), L.redacted_at.is_(None)
        )
    ).one()
    if not waiting:
        return
    every = settings.extract_every_turns
    due = flush
    if not due and every and (turns >= every or chars >= min(LONG_CHARS, settings.extract_input_chars)):
        # 지금 뽑는 중이면 그 작업이 새 줄까지 가져간다. 또 걸면 한두 줄짜리 추출이 뒤따른다
        due = not s.scalar(select(exists().where(Job.dedupe_key == _key(account, session_id), Job.status == "running")))
    jobs.enqueue(
        s,
        account,
        "extract",
        {"session_id": session_id},
        _key(account, session_id),
        0 if due else settings.extract_quiet_seconds,
        push_later=not due,
        pull_earlier=due,
    )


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
            jobs.enqueue(s, account, "extract", {"session_id": session_id}, _key(account, session_id))
    return len(rows)


def _fit(lines: list[dict], budget: int) -> list[dict]:
    """앞에서부터 글자 예산에 드는 줄까지. 첫 줄은 예산보다 길어도 넣는다 (그 줄 하나가 한 묶음이라야 앞으로 나아간다)."""
    used = 0
    for i, line in enumerate(lines):
        used += len(extract_line(line)) + 1  # 줄바꿈까지
        if i and used > budget:
            return lines[:i]
    return lines


def _tail[T](items: list[T], size: Callable[[T], int], budget: int) -> list[T]:
    """뒤에서부터 글자 예산에 드는 것만, 원래 순서로."""
    used, start = 0, len(items)
    while start and (used := used + size(items[start - 1])) <= budget:
        start -= 1
    return items[start:]


@dataclass(frozen=True)
class _Before:
    """이 묶음 앞의 일: 앞선 대화와 이 세션에서 이미 뽑은 노트 (오래된 것이 앞)."""

    lines: list[dict]
    notes: list[str]

    def then(self, lines: list[dict], notes: list[str]) -> _Before:
        return _Before([*self.lines, *lines], [*self.notes, *notes])

    def fit(self, budget: int) -> _Before:
        """모델에 줄 만큼만. 입력 한도가 작은 모델도 새 줄을 읽을 자리가 남게 각각 예산의 1/4까지."""
        return _Before(
            _tail(self.lines[-CONTEXT_LINES:], lambda ln: len(context_line(ln)) + 1, budget // 4),
            _tail(self.notes[-KNOWN_NOTES:], lambda body: len(body) + 3, budget // 4),
        )


def _before(s: Session, account: str, session_id: str, profile: str, first_id: int) -> _Before:
    """같은 칸의 것만 읽는다: 다른 칸의 글이 이 칸의 노트에 섞이지 않게."""
    L, E = RawLine, Episode
    lines = s.execute(
        select(L.id, L.line_uuid, L.role, L.text)
        .where(L.account == account, L.session_id == session_id, L.profile == profile, L.id < first_id, L.redacted_at.is_(None))
        .order_by(L.id.desc())
        .limit(CONTEXT_LINES)
    ).mappings()
    notes = s.scalars(
        select(E.body)
        .where(E.account == account, E.session_id == session_id, E.profile == profile, E.kind == "note", E.redacted_at.is_(None))
        .order_by(E.id.desc())
        .limit(KNOWN_NOTES)
    )
    return _Before([dict(r) for r in lines][::-1], list(notes)[::-1])


def _notes(
    app, lines: list[dict], before: _Before, repo: str | None, today: str, account: str, profile: str, job_id: int | None
) -> list[ExtractedNote]:
    """줄 묶음에서 노트를 뽑는다. 답이 출력 한도에서 잘리거나 입력이 길다고 거절되면 묶음을 반으로 나눠 다시 뽑는다.

    같은 크기로 다시 보내면 또 같은 답이 온다. 줄이 하나뿐이면 더 줄일 수 없어 그대로 올린다.
    """
    given = before.fit(app.settings.extract_input_chars)
    try:
        out, usage = app.llm.extract(lines, repo, today, context=given.lines, known=given.notes)
    except (OutputTruncated, InputTooLong) as e:
        if isinstance(e, OutputTruncated):  # 잘린 답은 돈이 나갔다. 거절된 요청은 사용량이 없다
            with app.db.tx() as s:
                metering.record_usage(s, e.usage, account, profile, job_id)
        if len(lines) == 1:
            raise
        mid = len(lines) // 2
        left = _notes(app, lines[:mid], before, repo, today, account, profile, job_id)
        after_left = before.then(lines[:mid], [n.body for n in left])
        return left + _notes(app, lines[mid:], after_left, repo, today, account, profile, job_id)
    with app.db.tx() as s:
        metering.record_usage(s, usage, account, profile, job_id)
    return out.notes


def _origin(note: ExtractedNote, fresh: list[dict]) -> str:
    """노트가 누구 말에서 나왔나. 직접 말했다는 모델의 답은 새 근거에 사용자 줄이 있을 때만 믿는다."""
    roles = {x["role"] for x in fresh}
    if "user" in roles:
        return "user" if note.said_by_user else "inferred"
    return "automation" if "automation" in roles else "inferred"


def _new_notes(
    notes: list[ExtractedNote], group: list[dict], context: list[dict], session_id: str, profile: str, repo: str | None
) -> tuple[list[episodes.NewEpisode], int]:
    """모델이 낸 노트 → 저장할 노트와, 새 줄에 근거가 없거나 본문이 비어 버린 수.

    근거에는 앞선 대화의 줄(제안)도 남기지만, 새 줄이 하나도 없으면 이미 지나간 이야기라 버린다.
    키는 note:{세션}:{새 줄 가운데 첫 줄}이고, 같은 첫 줄의 둘째 노트부터 :{순번}을 붙인다 (모델이 낸 순서, 1부터).
    순번이 없으면 한 줄에서 나온 사실 여럿이 같은 키가 되어 하나만 남는다. 첫째의 키에는 순번을 붙이지 않는다: 이미 저장된 노트를 다시 만들지 않으려고.
    글이 완전히 같은 노트는 모델이 되풀이한 것이라 하나만 남기고 순번도 쓰지 않는다.
    """
    new = {x["line_uuid"]: x for x in group}
    by_uuid = {x["line_uuid"]: x for x in context} | new
    seen: set[str] = set()
    nth: dict[str, int] = {}
    out: list[episodes.NewEpisode] = []
    dropped = 0
    for note in notes:
        body = note.body.strip()
        uuids = sorted((u for u in note.line_uuids if u in by_uuid), key=lambda u: by_uuid[u]["id"])
        fresh = [u for u in uuids if u in new]
        if not fresh or not body:
            dropped += 1
            continue
        if body in seen:
            continue
        seen.add(body)
        first = new[fresh[0]]
        n = nth.get(fresh[0], 0)
        nth[fresh[0]] = n + 1
        origin = _origin(note, [new[u] for u in fresh])
        # 직접 한 말의 때는 마지막 사용자 줄의 때다. 첫 줄(먼저 나온 제안)의 때면 그사이 고친 말에 진다
        spoken = [new[u] for u in fresh if new[u]["role"] == "user"] if origin == "user" else [first]
        out.append(
            episodes.NewEpisode(
                profile=profile,
                kind="note",
                body=body,
                idempotency_key=f"note:{session_id}:{fresh[0]}" + (f":{n}" if n else ""),
                key_id=first["key_id"] and str(first["key_id"]),
                agent=first["agent"],
                tool=first["tool"],
                repo=first["repo"] or repo,
                session_id=session_id,
                line_uuids=uuids,
                occurred_at=spoken[-1]["ts"],
                origin=origin,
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
    noted: set[str] = set()  # 새 노트가 나온 칸: 여기만 드림을 건다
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
                    select(L.id, L.profile, L.repo, L.agent, L.tool, L.key_id, L.line_uuid, L.role, L.text, L.ts)
                    .where(L.account == account, L.session_id == session_id, L.id > through, L.redacted_at.is_(None))
                    .order_by(L.id)
                    .limit(BATCH)
                ).mappings()
            ]
        if not lines:
            break
        lines = _fit(lines, app.settings.extract_input_chars)
        today = datetime.now(UTC).date().isoformat()
        groups: dict[str, list[dict]] = {}
        for line in lines:
            groups.setdefault(line["profile"], []).append(line)
        new: list[episodes.NewEpisode] = []
        for profile, group in groups.items():
            repo = next((x["repo"] for x in reversed(group) if x["repo"]), None)
            with app.db.tx() as s:
                before = _before(s, account, session_id, profile, group[0]["id"])
            notes = _notes(app, group, before, repo, today, account, profile, job_id)
            kept, dropped = _new_notes(notes, group, before.lines, session_id, profile, repo)
            new += kept
            skipped += dropped
            profiles.add(profile)
            if kept:
                noted.add(profile)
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
        for p in noted:
            jobs.enqueue(s, account, "dream", {"profile": p}, f"dream:{account}:{p}", app.settings.notes_to_dream_seconds)
    return {"notes": made, "skipped": skipped, "profiles": sorted(profiles)}
