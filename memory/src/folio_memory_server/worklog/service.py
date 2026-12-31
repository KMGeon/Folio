"""한 일 화면의 답과 만들기 요청, 그리고 예약.

저장은 칸마다 따로 되어 있다. 칸을 고르지 않으면 여기서 합친다. 화면이 3초마다 읽으므로 칸이나 한 일이 늘어도 조회 수는 늘지 않게 한다."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, defer

from folio_memory_server.db.models import Episode, Job, RawLine, Worklog, WorklogSince
from folio_memory_server.providers.base import NotConfigured
from folio_memory_server.shared.app import App
from folio_memory_server.worklog import clock, lines, pieces, store
from folio_memory_server.worklog.schemas import (
    WorkBar,
    WorkBlock,
    WorkEntry,
    WorkLink,
    WorklogDay,
    WorklogWeek,
    WorkNote,
    WorkPoint,
    WorkProject,
    WorkSource,
    WorkState,
    WorkStep,
    WorkWeekDay,
)

BACK = timedelta(days=7)  # 늦게 올라온 줄을 이만큼 앞의 날까지 저절로 정리한다
AGAIN = timedelta(minutes=30)  # 오늘 것은 정리한 지 이만큼 지나야 화면이 저절로 다시 부른다
SOON = timedelta(minutes=10)  # 이 안에 돌 작업은 만드는 중으로 본다. 실패해서 한 시간 넘게 쉬는 작업은 아니다
COLORS = 4  # 색을 입히는 저장소 수
NOTES, NOTE = 5, 200  # 한 일마다 보이는 노트 수와 글자 수


class _Work(NamedTuple):
    """저장된 한 일 하나."""

    profile: str
    day: date
    entry: dict[str, Any]
    blocks: list[clock.Block]


Rows = dict[tuple[str, str, date], Worklog]  # (칸, day·week, 날) → 행
Talks = dict[tuple[str, date], dict[str, int]]  # (칸, 날) → 셀 대화 (lines.between)


def read_day(app: App, account: str, profile: str | None, day: date) -> WorklogDay:
    zone = ZoneInfo(app.settings.timezone)
    today = clock.today(zone)
    monday = clock.week_of(day)
    with app.db.tx() as s:
        making, broken = _jobs(s, account, profile, [("day", day)])  # 맨 먼저: 뒤에 읽으면 막 끝난 작업의 옛 정리를 다 된 것으로 준다
        rows = _rows(s, account, profile, monday, monday + timedelta(days=6))  # 색은 그 주를 모두 보고 정한다
        talks = lines.between(s, account, profile, day, day, zone)
        week = _works(rows)
        works = [w for w in week if w.day == day]
        notes = _notes(s, account, works)
    starts_at, ends_at = clock.day_range(day, zone)
    return WorklogDay(
        day=day,
        today=today,
        timezone=zone.key,
        starts_at=starts_at,
        ends_at=ends_at,
        state=_state(rows, talks, day, zone, making and app.can_think, broken, day == today and app.can_think),
        summary=_summary(_bodies(rows, "day", day), works),
        minutes=_minutes(works),
        entries=[_entry(w, zone, notes.get(w.entry["key"], [])) for w in works],
        todos=_points(works, "todos"),
        decisions=_points(works, "decisions"),
        colors=_colors(week),
    )


def read_week(app: App, account: str, profile: str | None, day: date) -> WorklogWeek:
    zone = ZoneInfo(app.settings.timezone)
    today = clock.today(zone)
    monday = clock.week_of(day)
    last = min(monday + timedelta(days=6), today)
    days = [monday + timedelta(days=n) for n in range((last - monday).days + 1)]
    with app.db.tx() as s:
        making, _ = _jobs(s, account, profile, [("week", monday), *(("day", d) for d in days)])
        rows = _rows(s, account, profile, monday, last)
        talks = lines.between(s, account, profile, monday, last, zone)
    works = _works(rows)
    weeks = _bodies(rows, "week", monday)
    closed = {(p, t["day"], t["text"]) for p, body in weeks.items() for t in body["closed"]}
    return WorklogWeek(
        week=monday,
        today=today,
        timezone=zone.key,
        making=making and app.can_think,
        summary=_summary(weeks, works),
        minutes=_minutes(works),
        count=len(works),
        days=[_week_day(rows, talks, d, [w for w in works if w.day == d], zone) for d in days],
        projects=_projects(works, [body["projects"] for body in weeks.values()]),
        todos=_points(works, "todos", closed),
        decisions=_points(works, "decisions"),
        colors=_colors(works),
    )


def request(app: App, account: str, profile: str | None, day: date) -> None:
    """사람이 시킨 하루 만들기. 할 일이 있는 칸마다 작업을 넣고, 실패해서 쉬는 중이어도 바로 돌게 한다."""
    if not app.can_think:
        raise NotConfigured("정리용 AI가 설정되지 않았습니다. 관리자가 설정 화면에서 회사와 모델을 골라야 합니다")
    zone = ZoneInfo(app.settings.timezone)
    with app.db.tx() as s:
        rows = _rows(s, account, profile, day, day)
        for (name, _), found in sorted(lines.between(s, account, profile, day, day, zone).items()):
            if store.has_work(found, rows.get((name, "day", day))):
                store.enqueue(s, account, name, "day", day, after_success=True, pull_earlier=True)


# ── 읽기 ──


def _rows(s: Session, account: str, profile: str | None, first: date, last: date) -> Rows:
    W = Worklog
    mine = [W.account == account, W.day >= first, W.day <= last] + ([W.profile == profile] if profile else [])
    found = s.scalars(select(W).where(*mine).order_by(W.day, W.profile).options(defer(W.pieces)))  # 조각은 크고 여기서 쓰지 않는다
    return {(w.profile, w.span, w.day): w for w in found}


def _jobs(s: Session, account: str, profile: str | None, on: Iterable[tuple[store.Span, date]]) -> tuple[bool, set[str]]:
    """(만드는 중인 것이 있나, 마지막으로 끝난 작업이 실패한 칸)."""
    J = Job
    mine = [J.account == account, J.kind == "worklog", or_(*(J.payload.op("->>")(span) == day.isoformat() for span, day in on))]
    name = J.payload.op("->>")("profile")
    if profile:
        mine.append(name == profile)
    soon = or_(J.status == "running", and_(J.status == "queued", J.run_after <= func.now() + SOON))
    failed = func.max(J.finished_at).filter(J.status == "failed")
    # 다른 작업에 자리를 내준 done(last_error 있음)은 성공으로 치지 않는다 (shared/queue.py와 같은 규칙)
    ok = func.max(J.finished_at).filter(J.status == "done", J.last_error.is_(None))
    broken = func.coalesce(failed > ok, failed.is_not(None))
    each = s.execute(select(func.min(name), func.bool_or(soon), broken).where(*mine).group_by(J.dedupe_key)).all()
    return any(making for _, making, _ in each), {p for p, _, is_failed in each if is_failed}


def _notes(s: Session, account: str, works: list[_Work]) -> dict[str, list[WorkNote]]:
    """한 일의 이름 → 그 근거 줄에서 나온 노트. 저장한 줄 구간에는 다른 대화의 줄도 끼어 있어 칸과 대화를 함께 맞춘다."""
    E, L = Episode, RawLine
    talks = {talk for w in works for talk in w.entry["sessions"]}
    if not talks:
        return {}
    ends = [n for w in works for runs in w.entry["sessions"].values() for run in runs for n in run]
    # 몇 달 이어진 대화에는 노트와 줄이 수만 개다. 근거를 하나씩 풀어 같은 값으로 이어야 그날의 줄을 한 번만 읽는다
    N = (
        select(E.id, E.profile, E.session_id, E.body, func.unnest(E.source_line_uuids).label("source"))
        .where(E.account == account, E.kind == "note", E.redacted_at.is_(None), E.session_id.in_(talks))
        .subquery()
        .c
    )
    found: dict[tuple[str, str], list[tuple[int, int, str]]] = {}
    for profile, talk, line, note, body in s.execute(
        select(L.profile, L.session_id, L.id, N.id, N.body)
        .where(L.account == account, L.id.between(min(ends), max(ends)))
        .where(L.profile == N.profile, L.session_id == N.session_id, L.line_uuid == N.source)
    ):
        found.setdefault((profile, talk), []).append((line, note, body))
    out: dict[str, list[WorkNote]] = {}
    for w in works:
        mine = {
            note: body
            for talk, runs in w.entry["sessions"].items()
            for line, note, body in found.get((w.profile, talk), [])
            if any(first <= line <= last for first, last in runs)
        }
        # 넘치면 결과가 나온 뒤쪽을 남긴다
        out[w.entry["key"]] = [WorkNote(id=n, body=pieces.short(mine[n], NOTE)) for n in sorted(mine)[-NOTES:]]
    return out


# ── 답 만들기 ──


def _works(rows: Rows) -> list[_Work]:
    """그 하루들의 한 일, 시작한 차례로."""
    found = [
        _Work(w.profile, w.day, e, store.load_blocks(e))
        for (_, span, _), w in rows.items()
        if span == "day" and w.body
        for e in w.body["entries"]
    ]
    return sorted(found, key=lambda w: w.blocks[0])


def _minutes(works: Iterable[_Work]) -> int:
    """겹친 시간은 한 번만 센다."""
    return clock.minutes(clock.union(b for w in works for b in w.blocks))


def _by_repo(works: Iterable[_Work]) -> list[tuple[str | None, list[_Work]]]:
    """저장소마다의 한 일, 많이 쓴 것부터. 같으면 먼저 나온 것부터다."""
    out: dict[str | None, list[_Work]] = {}
    for w in works:
        out.setdefault(w.entry["repo"], []).append(w)
    return sorted(out.items(), key=lambda x: _minutes(x[1]), reverse=True)


def _colors(week: list[_Work]) -> list[str]:
    """그 주에 시간을 많이 쓴 저장소 넷을 처음 나온 차례로. 하루와 주가 같은 색을 쓰게 언제나 한 주를 보고 정한다."""
    most = [repo for repo, _ in _by_repo(week) if repo][:COLORS]
    return [repo for repo in dict.fromkeys(w.entry["repo"] for w in week) if repo in most]


def _bodies(rows: Rows, span: store.Span, day: date) -> dict[str, dict[str, Any]]:
    """칸 → 그 하루나 주의 정리. 아직 만들지 않았거나 비운 칸은 빠진다."""
    return {p: w.body for (p, kind, on), w in rows.items() if kind == span and on == day and w.body is not None}


def _summary(bodies: dict[str, dict[str, Any]], works: list[_Work]) -> list[str]:
    """칸마다 한 줄, 활동이 긴 칸부터."""
    longest = sorted(bodies, key=lambda p: _minutes(w for w in works if w.profile == p), reverse=True)
    return [bodies[p]["summary"] for p in longest if bodies[p]["summary"]]


def _points(works: list[_Work], name: str, closed: Collection[tuple[str, str, str]] = ()) -> list[WorkPoint]:
    """남은 일(todos)이나 정한 것(decisions). closed: 그 주 안에서 끝난 (칸, 날, 글)."""
    return [
        WorkPoint(text=text, day=w.day, key=w.entry["key"])
        for w in works
        for text in w.entry[name]
        if (w.profile, w.day.isoformat(), text) not in closed
    ]


def _state(rows: Rows, talks: Talks, day: date, zone: ZoneInfo, making: bool, broken: set[str], can_be_due: bool) -> WorkState:
    """그날의 모든 칸을 합친 상태. 하나라도 만드는 중이거나 실패했으면 화면이 저절로 다시 부르지 않는다.

    실패(broken)는 할 일이 남은 칸의 것만 센다. 지운 칸의 작업도 큐에 남는데, 다시 만들 것이 없으면 단추로도 풀 수 없다."""
    made = {p: w.generated_at for (p, span, on), w in rows.items() if span == "day" and on == day and w.body and w.generated_at}
    waits = [p for (p, _), found in talks.items() if store.has_work(found, rows.get((p, "day", day)))]
    failed = not broken.isdisjoint(waits)
    old = datetime.now(UTC) - AGAIN
    return WorkState(
        making=making,
        failed=failed and not making,
        is_due=can_be_due and not making and not failed and any(p not in made or made[p] < old for p in waits),
        unread=sum(len(store.unread(found, rows.get((p, "day", day)))) for (p, _), found in talks.items()),
        conversations=sum(map(len, talks.values())),
        generated_at=max(made.values()).astimezone(zone) if made else None,
    )


def _entry(w: _Work, zone: ZoneInfo, notes: list[WorkNote]) -> WorkEntry:
    e = w.entry
    return WorkEntry(
        key=e["key"],
        profile=w.profile,
        title=e["title"],
        detail=e["detail"],
        repo=e["repo"],
        sources=[WorkSource(**x) for x in e["sources"]],
        start=w.blocks[0][0].astimezone(zone),
        end=w.blocks[-1][1].astimezone(zone),
        minutes=clock.minutes(w.blocks),
        blocks=[WorkBlock(start=a.astimezone(zone), end=b.astimezone(zone)) for a, b in w.blocks],
        outputs=e["outputs"],
        is_done=e["is_done"],
        steps=[WorkStep(at=datetime.fromisoformat(x["at"]).astimezone(zone), text=x["text"]) for x in e["steps"]],
        notes=notes,
    )


def _week_day(rows: Rows, talks: Talks, day: date, works: list[_Work], zone: ZoneInfo) -> WorkWeekDay:
    starts_at, ends_at = clock.day_range(day, zone)
    bodies = _bodies(rows, "day", day)
    repos = _by_repo(works)
    bars = [(block, repo) for repo, some in repos for block in clock.union(b for w in some for b in w.blocks)]
    return WorkWeekDay(
        day=day,
        starts_at=starts_at,
        ends_at=ends_at,
        summary=_summary(bodies, works),
        minutes=_minutes(works),
        count=len(works),
        conversations=sum(len(found) for (_, on), found in talks.items() if on == day),
        is_made=bool(bodies),
        repos=[repo for repo, _ in repos if repo],
        bars=[WorkBar(repo=repo, start=a.astimezone(zone), end=b.astimezone(zone)) for (a, b), repo in sorted(bars, key=lambda x: x[0])],
    )


def _projects(works: list[_Work], said: list[dict[str, str]]) -> list[WorkProject]:
    """said: 칸마다 AI가 쓴 저장소 → 한 문장."""
    return [
        WorkProject(
            repo=repo,
            text=" ".join(x[repo] for x in said if repo in x) if repo else "",
            minutes=_minutes(some),
            entries=[WorkLink(day=w.day, key=w.entry["key"], title=w.entry["title"]) for w in some],
        )
        for repo, some in _by_repo(works)
    ]


# ── 예약 ──


def enqueue_due(app: App) -> int:
    """어제까지의 읽지 않은 날과, 다시 합쳐야 하는 하루·주에 작업을 건다. 오늘은 넣지 않는다 (화면이 부른다).

    켠 날 전의 날은 사람이 단추로 시작한 것만 이어서 끝낸다: 업데이트하자마자 지난 대화가 모두 AI로 가지 않게 한다."""
    zone = ZoneInfo(app.settings.timezone)
    today = clock.today(zone)
    W = Worklog
    with app.db.tx() as s:
        due: set[tuple[str, str, store.Span, date]] = set()
        since = s.scalar(select(WorklogSince.since))
        if since and (first := max(clock.today(zone, since), today - BACK)) < today:
            start, end = clock.day_range(first, zone)[0], clock.day_range(today, zone)[0]
            due |= {(account, profile, "day", day) for account, profile, day in lines.unread_days(s, start, end, zone.key)}
        stale = select(W.account, W.profile, W.span, W.day).where(W.stale, or_(W.span == "week", W.day < today))
        due |= {(account, profile, "week" if span == "week" else "day", day) for account, profile, span, day in s.execute(stale)}
        # 도는 중인 것을 또 넣으면, 그 작업이 실패할 때 새 작업에 자리를 내주고 끝나 쉬는 시간이 걸리지 않는다
        running = set(s.scalars(select(Job.dedupe_key).where(Job.kind == "worklog", Job.status == "running")))
        due = {x for x in due if store.key(*x) not in running}
        for account, profile, span, day in sorted(due):  # 언제나 같은 차례로 넣어, 함께 예약하는 작업자끼리 서로 기다리지 않게 한다
            # 쌓인 줄이 한꺼번에 올라오는 동안 거듭 만들지 않게 조금 늦춘다
            store.enqueue(s, account, profile, span, day, delay_seconds=app.settings.extract_quiet_seconds)
    return len(due)
