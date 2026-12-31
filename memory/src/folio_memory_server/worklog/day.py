"""하루를 만든다: 읽지 않은 대화에서 조각을 뽑아 저장하고, 그날의 모든 조각을 한 일로 합친다."""

from __future__ import annotations

from datetime import date
from itertools import groupby
from typing import Any
from zoneinfo import ZoneInfo

from folio_memory_server.providers.base import Usage
from folio_memory_server.providers.llm.prompting import work_piece
from folio_memory_server.providers.llm.schemas import WorkDay, WorkMerge
from folio_memory_server.shared.app import App
from folio_memory_server.worklog import clock, lines, pieces, store


def run(app: App, account: str, profile: str, day: date, job_id: int | None = None) -> dict[str, int]:
    """할 일이 없으면 AI를 부르지 않는다. 만드는 사이에 읽은 것이 바뀌면 처음부터 다시 한다 (저장한 대화는 다시 읽지 않는다)."""
    zone = ZoneInfo(app.settings.timezone)
    read = 0
    for _ in range(store.TRIES):
        with app.db.tx() as s:
            talks = lines.conversations(s, account, profile, day, zone)
            w = store.row(s, account, profile, "day", day)
            if not store.has_work(talks, w):
                return {"conversations_read": read, "entries": _count(w.body if w else None)}
            unread = store.unread(talks, w)
            gone = (w.read.keys() if w else set()) - talks.keys()
        if gone:
            with app.db.tx() as s:
                store.save_pieces(s, account, profile, day, {}, gone)
        n = _read(app, account, profile, day, zone, unread, job_id)
        read += n
        if n == len(unread) and (body := _merge(app, account, profile, day, zone, job_id)) is not None:
            return {"conversations_read": read, "entries": _count(body)}
    raise store.Changed(f"worklog {day}: kept changing while being made")


def _count(body: dict[str, Any] | None) -> int:
    return len(body["entries"]) if body else 0


def _read(app: App, account: str, profile: str, day: date, zone: ZoneInfo, sessions: list[str], job_id: int | None) -> int:
    """대화를 끝까지 읽을 때마다 그 조각을 저장한다. 도중에 멈춰도 읽은 대화는 다시 보내지 않는다. 저장한 대화 수를 준다.

    AI는 함께 받은 다른 대화의 글을 어느 조각에든 적을 수 있다. 그래서 그 답이 본 줄이 하나라도 그사이 가려졌으면 모두 버린다."""
    with app.db.tx() as s:
        found = lines.read(s, account, profile, day, zone, sessions)
    talks = {c: [ln["id"] for ln in talk] for c, talk in groupby(found, key=lambda ln: ln["conversation"])}
    left = {c: len(ids) for c, ids in talks.items()}
    made: dict[str, list[dict[str, Any]]] = {c: [] for c in talks}
    saved = 0
    for batch in pieces.batches(found, app.settings.extract_input_chars):
        for p in pieces.make(app, batch, account, profile, job_id):
            made[p["session"]].append(p)
        for ln in batch:
            left[ln["conversation"]] -= 1
        done = {c: (max(talks[c]), made[c]) for c in dict.fromkeys(ln["conversation"] for ln in batch) if not left[c]}
        seen = {ln["id"] for ln in batch}.union(*(talks[c] for c in done))  # 긴 대화는 앞 묶음에서 보낸 줄까지
        with app.db.tx() as s:
            store.lock(s, account)
            if lines.still_there(s, account, profile, list(seen)):
                store.save_pieces(s, account, profile, day, done, ())
                saved += len(done)
    return saved


def _merge(app: App, account: str, profile: str, day: date, zone: ZoneInfo, job_id: int | None) -> dict[str, Any] | None:
    """저장한 조각을 합쳐 하루를 쓴다. 그사이 조각이 바뀌었거나 행이 없어졌으면 None."""
    with app.db.tx() as s:
        w = store.row(s, account, profile, "day", day)
    if w is None:
        return None
    if not w.stale:  # 함께 만들던 작업자가 끝냈다
        return w.body
    body, model = _compose(app, account, profile, day, zone, w.pieces, job_id)
    with app.db.tx() as s:
        return body if store.save_day(s, account, profile, day, w.pieces, body, model) else None


def _minutes(work: dict[str, Any]) -> int:
    return clock.minutes(store.load_blocks(work))


def _fit(asked: list[dict[str, Any]], budget: int) -> list[dict[str, Any]]:
    """예산에 드는 조각만. 넘치면 설명부터 빼고, 그래도 넘는 조각은 합치지 않고 그대로 한 줄이 된다."""
    if sum(len(work_piece(p)) + 1 for p in asked) > budget:
        asked = [{**p, "detail": ""} for p in asked]
    out, used = [], 0
    for p in asked:
        size = len(work_piece(p)) + 1
        if used + size <= budget:
            out.append(p)
            used += size
    return out


def _compose(
    app: App, account: str, profile: str, day: date, zone: ZoneInfo, stored: list[dict[str, Any]], job_id: int | None
) -> tuple[dict[str, Any], str | None]:
    """조각 → (하루의 본문, 쓴 모델). 조각이 없으면 AI를 부르지 않고 빈 하루로 끝낸다."""
    by_id = dict(enumerate(sorted(stored, key=lambda p: store.load_blocks(p)[0]), 1))
    asked = [
        {**p, "id": i, "at": store.load_blocks(p)[0][0].astimezone(zone).strftime("%H:%M"), "minutes": _minutes(p)}
        for i, p in by_id.items()
    ]
    # 한 줄이 되는 조각은 저장소가 같다. 저장소끼리 모아 두면 답이 잘려 반으로 나눠 물어도 같은 일이 덜 갈라진다
    given = sorted(_fit(asked, app.settings.extract_input_chars), key=lambda p: p["repo"] or "")

    def ask(part: list[dict[str, Any]]) -> tuple[WorkDay, Usage | None]:
        return app.llm.work_day(day.isoformat(), sorted(part, key=lambda p: p["id"]))  # AI는 시각 차례로 읽는다

    answers = pieces.in_halves(app, ask, given, account, profile, job_id) if given else []
    free = dict(by_id)  # 아직 어느 한 일에도 들어가지 않은 조각
    entries = []
    for sent, out, _ in answers:
        known = {p["id"] for p in sent}
        for m in out.entries:
            parts = [free.pop(i) for i in dict.fromkeys(m.piece_ids) if i in known and i in free]
            if parts:
                entries.append(_entry(m, parts))
    for i, p in free.items():  # AI는 합친 것만 적는다. 나머지 조각은 글 그대로 한 줄이다
        alone = {k: p[k] for k in ("title", "detail", "outputs", "is_done", "todos", "decisions")}
        entries.append(_entry(WorkMerge(piece_ids=[i], **alone), [p]))
    entries.sort(key=lambda e: store.load_blocks(e)[0])
    _name(entries, profile)
    summary = pieces.summary(out.summary for _, out, _ in answers)
    if entries and not summary:
        summary = max(entries, key=_minutes)["title"]
    return {"summary": summary, "entries": entries}, next((usage.model for _, _, usage in answers if usage), None)


def _entry(m: WorkMerge, parts: list[dict[str, Any]]) -> dict[str, Any]:
    """한 일 하나. 글은 AI의 것이고 시각·저장소·근거는 조각의 것이다."""
    by_length = sorted(parts, key=_minutes, reverse=True)
    steps = {(x["at"], x["text"]): x for p in parts for x in p["steps"]}
    sessions: dict[str, list[list[int]]] = {}
    for p in parts:
        sessions.setdefault(p["session"], []).extend(p["lines"])
    return {
        "title": pieces.short(m.title, pieces.TITLE) or by_length[0]["title"],
        "detail": pieces.short(m.detail, pieces.DETAIL) or by_length[0]["detail"],
        "repo": next((p["repo"] for p in by_length if p["repo"]), None),
        "sources": pieces.sources(x for p in parts for x in p["sources"]),
        "outputs": pieces.short_list(m.outputs, {n for p in parts for n in p["refs"]}),
        "is_done": m.is_done,
        "todos": pieces.short_list(m.todos),
        "decisions": pieces.short_list(m.decisions),
        "steps": [steps[k] for k in sorted(steps)][-pieces.ITEMS :],  # 넘치면 결과가 나온 뒤쪽을 남긴다
        "blocks": store.dump_blocks(clock.join(store.load_blocks(p) for p in parts)),
        "sessions": sessions,
    }


def _name(entries: list[dict[str, Any]], profile: str) -> None:
    """화면이 줄을 가리키는 이름: 칸과 첫 근거 줄. 한 줄에서 두 일이 시작했으면 순번을 붙인다."""
    seen: dict[str, int] = {}
    for e in entries:
        key = f"{profile}-{min(first for runs in e['sessions'].values() for first, _ in runs)}"
        seen[key] = seen.get(key, 0) + 1
        e["key"] = key if seen[key] == 1 else f"{key}-{seen[key]}"
