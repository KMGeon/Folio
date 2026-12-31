"""한 일의 행 읽기·쓰기와 작업 넣기.

쓰기는 모두 계정마다의 잠금 안에서 한다. AI가 답하는 사이에 읽은 것이 바뀌었으면(가리기, 지우기, 다른 작업자) 쓰지 않는다:
가린 글이 뒤늦게 저장된 정리로 되살아나지 않게 한다."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from datetime import date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, func, or_, select, tuple_
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Worklog
from folio_memory_server.shared import queue as jobs
from folio_memory_server.shared.mask import MASK
from folio_memory_server.worklog import clock

Span = Literal["day", "week"]
TRIES = 3  # 만드는 사이에 읽은 것이 바뀌면 처음부터 다시 하는 횟수
# AI가 쓴 글이 든 칸. 나머지(시각·줄 번호·대화 id·저장소·key·refs)는 가릴 문구와 겹쳐도 그대로 둔다: 바꾸면 화면이 읽지 못한다
_WORDS = frozenset({"summary", "title", "detail", "outputs", "todos", "decisions", "text", "projects"})
CUT = 4  # 잘린 글의 끝이 가릴 문구의 앞 네 글자부터 맞으면 그 문구로 본다


class Changed(RuntimeError):
    """만들 때마다 읽은 것이 바뀌었다. 작업을 실패로 끝내 큐가 나중에 다시 돌리게 한다."""


def day_key(account: str, profile: str, day: date) -> str:
    return f"worklog:{account}:{profile}:{day.isoformat()}"


def week_key(account: str, profile: str, week: date) -> str:
    return f"worklog-week:{account}:{profile}:{week.isoformat()}"


def key(account: str, profile: str, span: Span, day: date) -> str:
    return (day_key if span == "day" else week_key)(account, profile, day)


def enqueue(s: Session, account: str, profile: str, span: Span, day: date, **when: Any) -> None:
    """하루나 주를 만드는 작업을 넣는다. when은 queue.enqueue의 때 고르기 그대로다."""
    jobs.enqueue(s, account, "worklog", {"profile": profile, span: day.isoformat()}, key(account, profile, span, day), **when)


def dump_blocks(blocks: list[clock.Block]) -> list[list[str]]:
    return [[start.isoformat(), end.isoformat()] for start, end in blocks]


def load_blocks(work: dict[str, Any]) -> list[clock.Block]:
    """저장한 조각이나 한 일의 시각 묶음."""
    return [(datetime.fromisoformat(start), datetime.fromisoformat(end)) for start, end in work["blocks"]]


def lock(s: Session, account: str) -> None:
    """다른 잠금을 모두 잡은 뒤에 마지막으로 잡는다. 그래야 서로 기다리다 멈추지 않는다. 행은 이 뒤에 읽는다."""
    s.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"worklog:{account}", 0))))


def row(s: Session, account: str, profile: str, span: Span, day: date) -> Worklog | None:
    W = Worklog
    return s.scalar(select(W).where(W.account == account, W.profile == profile, W.span == span, W.day == day))


def bodies(s: Session, account: str, profile: str, week: date) -> dict[date, dict[str, Any]]:
    """그 주의 정리한 하루들."""
    W = Worklog
    mine = [W.account == account, W.profile == profile, W.span == "day", W.day >= week, W.day < week + timedelta(days=7)]
    return {day: body for day, body in s.execute(select(W.day, W.body).where(*mine).order_by(W.day)) if body is not None}


def unread(conversations: dict[str, int], w: Worklog | None) -> list[str]:
    """읽은 뒤로 새 줄이 생긴 대화."""
    read = w.read if w else {}
    return [c for c, last in conversations.items() if last > read.get(c, 0)]


def has_work(conversations: dict[str, int], w: Worklog | None) -> bool:
    """이 날에 할 일이 있나. 하루 작업, 단추, 화면이 모두 이 판단을 쓴다."""
    return bool(unread(conversations, w)) or (w is not None and w.stale)


def save_pieces(
    s: Session, account: str, profile: str, day: date, done: dict[str, tuple[int, list[dict[str, Any]]]], gone: Collection[str]
) -> None:
    """끝까지 읽은 대화의 조각을 갈아 끼운다. done: 대화 → (읽은 마지막 줄, 조각), gone: 더는 셀 수 없어 조각을 버릴 대화."""
    lock(s, account)
    w = row(s, account, profile, "day", day)
    read, kept = (w.read, w.pieces) if w else ({}, [])
    fresh = {c: v for c, v in done.items() if v[0] > read.get(c, 0)}  # 같은 날을 함께 만드는 작업자가 더 읽었으면 그쪽이 남는다
    out = {*fresh, *gone}
    if not out or (w is None and not fresh):  # 버릴 것만 있는데 행이 없다: 그사이 칸을 지웠다
        return
    if w is None:
        w = Worklog(account=account, profile=profile, span="day", day=day)
        s.add(w)
    w.read = {c: last for c, last in read.items() if c not in out} | {c: last for c, (last, _) in fresh.items()}
    w.pieces = [p for p in kept if p["session"] not in out] + [p for _, pieces in fresh.values() for p in pieces]
    w.stale = True


def save_day(
    s: Session, account: str, profile: str, day: date, seen: list[dict[str, Any]], body: dict[str, Any], model: str | None
) -> bool:
    """합친 하루를 쓰고 그 주를 다시 만들게 한다. 합칠 때 본 조각(seen)이 지금 조각과 다르거나 행이 없어졌으면 쓰지 않는다."""
    lock(s, account)
    w = row(s, account, profile, "day", day)
    if w is None or w.pieces != seen:
        return False
    _write(w, body, model)
    monday = clock.week_of(day)
    if week := row(s, account, profile, "week", monday):
        week.stale = True
    else:
        s.add(Worklog(account=account, profile=profile, span="week", day=monday))
    enqueue(s, account, profile, "week", monday)
    return True


def save_week(
    s: Session, account: str, profile: str, week: date, seen: dict[date, dict[str, Any]], body: dict[str, Any], model: str | None
) -> bool:
    """주를 쓴다. 읽은 하루들(seen)이 지금과 다르거나 행이 없어졌으면 쓰지 않는다. 가리기는 만든 때를 바꾸지 않아 내용으로 견준다."""
    lock(s, account)
    w = row(s, account, profile, "week", week)
    if w is None or bodies(s, account, profile, week) != seen:
        return False
    _write(w, body, model)
    return True


def _write(w: Worklog, body: dict[str, Any], model: str | None) -> None:
    w.body, w.stale, w.generated_at = body, False, func.now()
    if model:  # AI를 부르지 않고 끝낸 빈 날은 마지막으로 쓴 모델을 그대로 둔다
        w.model = model


# ── 가리기 (privacy/service.py가 부른다) ──


def _may_hold(session_id: str) -> ColumnElement[bool]:
    """그 대화의 글이 있을 수 있는 하루: 읽은 대화이거나, 다른 대화의 조각에 섞였거나, 다시 합치지 못해 옛 정리에만 남았거나."""
    W = Worklog
    return or_(W.read.has_key(session_id), W.pieces.contains([{"also": [session_id]}]), W.stale)


def mask_text(s: Session, account: str, session_id: str | None, since: datetime, phrases: Collection[str]) -> None:
    """문구로 가린다. 노트의 대화가 든 하루, 노트가 들어온 때(since) 뒤에 만든 정리, 아직 합치지 못한 조각이 있는 하루, 그 하루들의 주.

    대화가 든 하루는 만든 때와 상관없이 찾는다: 노트를 뽑기 전에 만든 정리에도 같은 문구가 있다."""
    lock(s, account)
    W = Worklog
    near = _may_hold(session_id) if session_id else W.stale
    found = list(s.scalars(select(W).where(W.account == account, or_(W.generated_at >= since, near))))
    weeks = {(w.profile, clock.week_of(w.day)) for w in found if w.span == "day"}
    found += s.scalars(select(W).where(W.account == account, W.span == "week", tuple_(W.profile, W.day).in_(weeks)))
    mask = _masker(phrases)
    for w in found:
        w.pieces, w.body = _mask(w.pieces, mask), _mask(w.body, mask)


def _masker(phrases: Iterable[str]) -> Callable[[str], str]:
    """저장한 글은 빈칸을 하나로 줄이고 한도에서 자른 것이다 (pieces.short). 줄인 꼴의 문구와, 잘려서 앞부분만 남은 문구도 가린다."""
    known = sorted({x for ph in phrases for x in (ph, " ".join(ph.split())) if x}, key=len, reverse=True)

    def mask(text: str) -> str:
        if text.endswith("…"):  # 잘린 꼬리를 먼저 본다: 짧은 문구를 먼저 바꾸면 긴 문구의 앞부분을 알아볼 수 없다
            kept = text[:-1]
            sizes = (n for ph in known for n in range(CUT, min(len(ph) + 1, len(text))) if kept.endswith(ph[:n]))
            if tail := max(sizes, default=0):
                text = f"{kept[:-tail]}{MASK}…"
        for ph in known:
            text = text.replace(ph, MASK)
        return text

    return mask


def _mask(value: Any, mask: Callable[[str], str], words: bool = False) -> Any:
    if isinstance(value, str):
        return mask(value) if words else value
    if isinstance(value, list):
        return [_mask(v, mask, words) for v in value]
    if isinstance(value, dict):
        return {k: _mask(v, mask, words or k in _WORDS) for k, v in value.items()}
    return value


def forget(s: Session, account: str, session_id: str) -> list[tuple[str, date]]:
    """그 대화를 읽지 않은 것으로 되돌리고, 그 대화가 든 하루와 그 주의 정리를 비운다. 다시 만들 (칸, 날)을 준다.

    AI의 답 하나를 그 대화와 나눠 가진 대화도 함께 되돌린다: 그 조각에도 가린 글이 담겨 있다."""
    lock(s, account)
    W = Worklog
    out = []
    for w in s.scalars(select(W).where(W.account == account, W.span == "day", _may_hold(session_id))).all():
        answers = [{p["session"], *p.get("also", ())} for p in w.pieces]
        gone = set().union({session_id}, *(talks for talks in answers if session_id in talks))
        entries = w.body["entries"] if w.body else []
        if gone.isdisjoint(w.read) and not any(session_id in e["sessions"] for e in entries):
            continue
        w.read = {c: last for c, last in w.read.items() if c not in gone}
        w.pieces = [p for p in w.pieces if p["session"] not in gone]
        for made in (w, row(s, account, w.profile, "week", clock.week_of(w.day))):
            if made:
                made.body, made.generated_at, made.stale = None, None, True
        out.append((w.profile, w.day))
    return out
