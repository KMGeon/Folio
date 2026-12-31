"""드림 기록: 드림(과 돌아보기)이 무엇을 바꿨나. 드림 화면이 읽는다.

드림이 이미 남긴 것만 모아 읽고 새로 저장하지 않는다: 페이지 이력(run_id가 있는 판), 반영한 카드, 브리프 판, 보류 표시.
카드가 한 큰 변경(합치기·나누기·이름 바꾸기·공용으로 올리기)이 남긴 페이지 이력에는 card_id만 있어, 고친 페이지로 두 번 세지 않는다.
하루는 설정한 시간대로 자른다. 목록은 바꾼 것이 있는 날을 며칠씩 주고, 더 앞은 before로 이어 읽는다."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from itertools import groupby
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Date, Row, Select, SQLColumnExpression, cast, func, select
from sqlalchemy.orm import Session, aliased

from folio_memory_server.db.models import Brief, Card, Episode, EpisodeMark, Page, PageHistory, Run
from folio_memory_server.pages import marks
from folio_memory_server.pages.briefs import LEGACY
from folio_memory_server.pages.line_diff import LineChange, changed_lines
from folio_memory_server.shared.app import App

PAGE_DAYS = 3  # 고친 페이지는 하루에도 수십 장이라 며칠만
FEW_DAYS = 14  # 큰 변경과 브리프는 드물다
NOTE_EXCERPT = 600  # 근거·보류 노트를 보이는 글자 수. 전체는 기억 화면에 있다


def today(app: App) -> date:
    return datetime.now(_zone(app)).date()


def _zone(app: App) -> ZoneInfo:
    return ZoneInfo(app.settings.timezone)


def _start(day: date, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, zone)


def _between(at: SQLColumnExpression[Any], first: date, last: date, zone: ZoneInfo) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    """at이 first부터 last까지(둘 다 넣어서)인 조건."""
    return at >= _start(first, zone), at < _start(last + timedelta(days=1), zone)


def _days(
    s: Session, q: Select, at: SQLColumnExpression[Any], zone: ZoneInfo, before: date | None, n: int
) -> tuple[list[date], date | None]:
    """q에 줄이 있는 날을 새것부터 n일, 그리고 더 있으면 다음에 줄 before."""
    day = cast(func.timezone(zone.key, at), Date)
    if before is not None:
        q = q.where(at < _start(before, zone))
    found = list(s.scalars(q.with_only_columns(day).order_by(None).group_by(day).order_by(day.desc()).limit(n + 1)))
    return found[:n], found[n - 1] if len(found) > n else None


def _by_day(rows: Sequence, at: str, zone: ZoneInfo) -> list[tuple[date, list]]:
    """시각이 새것부터인 줄을 날마다 묶는다."""
    return [(day, list(mine)) for day, mine in groupby(rows, key=lambda r: getattr(r, at).astimezone(zone).date())]


def overview(app: App, account: str) -> dict:
    """화면 위의 숫자: 오늘 고친 페이지, 큰 변경, 브리프와 지금 보류 중인 노트."""
    zone, day = _zone(app), today(app)
    with app.db.tx() as s:
        edits = s.execute(_page_edits(account).where(*_between(PageHistory.created_at, day, day, zone))).all()
        moves = s.execute(_moves(account).where(*_between(Card.decided_at, day, day, zone))).all()
        briefs = s.execute(_brief_edits(account).where(*_between(Brief.approved_at, day, day, zone))).all()
        held = s.execute(
            _held(account).with_only_columns(func.count().filter(~marks.closed()), func.count().filter(marks.closed())).order_by(None)
        ).one()
    lines = [x for b in briefs for x in _brief_lines(b)]
    return {
        "day": day.isoformat(),
        "timezone": zone.key,
        "pages": _page_counts(edits),
        "cards": len(moves),
        "briefs": {
            "edits": len(briefs),
            "added": sum(1 for x in lines if x["after"] is not None and x["before"] is None),
            "changed": sum(1 for x in lines if x["after"] is not None and x["before"] is not None),
            "removed": sum(1 for x in lines if x["after"] is None),
        },
        "held": {"waiting": held[0], "closed": held[1]},
    }


# ── 고친 페이지 ──


def _page_edits(account: str) -> Select:
    """드림이나 돌아보기가 쓴 페이지 판 (새것부터)."""
    H = PageHistory
    return (
        select(H.version, H.change, H.created_at, Page.id, Page.profile, Page.type, Page.slug, Page.title, Page.pinned)
        .join(Page, Page.id == H.page_id)
        .where(Page.account == account, H.run_id.is_not(None))
        .order_by(H.created_at.desc(), H.id.desc())
    )


def _page_counts(edits: Sequence) -> dict:
    return {"changed": len({e.id for e in edits}), "created": len({e.id for e in edits if e.version == 1}), "edits": len(edits)}


def pages(app: App, account: str, before: date | None) -> dict:
    """날마다 고친 페이지. 하루에 여러 번 고쳤어도 페이지마다 한 줄이고, 고친 횟수와 마지막 변경을 준다."""
    zone, q = _zone(app), _page_edits(account)
    with app.db.tx() as s:
        days, more = _days(s, q, PageHistory.created_at, zone, before, PAGE_DAYS)
        rows = s.execute(q.where(*_between(PageHistory.created_at, days[-1], days[0], zone))).all() if days else []
    out = []
    for day, edits in _by_day(rows, "created_at", zone):
        mine: dict[int, dict] = {}
        for e in edits:  # 새것부터라 처음 만난 줄이 그날의 마지막 변경이다
            row = mine.setdefault(
                e.id,
                {
                    **{k: getattr(e, k) for k in ("id", "profile", "type", "slug", "title", "pinned", "change")},
                    "at": e.created_at,
                    "edits": 0,
                    "created": False,
                },
            )
            row["edits"] += 1
            row["created"] = row["created"] or e.version == 1
        out.append({"day": day.isoformat(), **_page_counts(edits), "pages": list(mine.values())})
    return {"days": out, "next_before": more and more.isoformat()}


def page_edits(app: App, account: str, page_id: int, day: date) -> dict | None:
    """페이지 하나를 그날 고친 것들 (새것부터): 바뀐 줄과 근거 노트. 없는 페이지면 None."""
    H, M, zone = PageHistory, EpisodeMark, _zone(app)
    # 이력에는 고치기 전 글만 있다. 고친 뒤의 글은 다음 판의 고치기 전 글이고, 마지막 판이면 지금 본문이다
    after = func.lead(H.previous_current).over(order_by=H.version).label("after")
    versions = select(H.id, H.version, H.change, H.previous_current, H.run_id, H.created_at, after).where(H.page_id == page_id).subquery()
    v = versions.c
    with app.db.tx() as s:
        current = s.scalar(select(Page.current).where(Page.id == page_id, Page.account == account))
        if current is None:
            return None
        rows = s.execute(
            select(v.version, v.change, v.previous_current, v.after, v.run_id, v.created_at, Run.kind)
            .join(Run, Run.id == v.run_id)
            .where(*_between(v.created_at, day, day, zone))
            .order_by(v.version.desc())
        ).all()
        # 나중 드림이 '이미 있는 사실'로 넘긴 노트에도 이 페이지의 판 번호가 적힌다. 그 판을 쓴 실행의 표시만 근거다
        notes = s.execute(
            select(M.page_version, M.run_id, *_note_columns())
            .join(Episode, Episode.id == M.episode_id)
            .where(M.page_id == page_id, M.outcome == "used", M.run_id.in_([r.run_id for r in rows]))
            .order_by(Episode.id)
        ).all()
    return {
        "id": page_id,
        "day": day.isoformat(),
        "edits": [
            {
                "version": r.version,
                "at": r.created_at,
                "change": r.change,
                "by": r.kind,
                "lines": changed_lines(r.previous_current or "", current if r.after is None else r.after),
                "notes": [_note(n) for n in notes if (n.page_version, n.run_id) == (r.version, r.run_id)],
            }
            for r in rows
        ],
    }


def _note_columns() -> tuple:
    said = func.coalesce(Episode.occurred_at, Episode.received_at).label("said_at")
    return Episode.id, func.left(Episode.body, NOTE_EXCERPT + 1).label("body"), Episode.profile, Episode.agent, said


def _note(n: Row) -> dict:
    body = n.body if len(n.body) <= NOTE_EXCERPT else f"{n.body[:NOTE_EXCERPT]}…"
    return {"id": n.id, "body": body, "profile": n.profile, "agent": n.agent, "at": n.said_at}


# ── 큰 변경 ──


def _moves(account: str) -> Select:
    """반영한 카드 가운데 페이지를 옮긴 것 (새것부터). 브리프 카드는 브리프 목록에 있다."""
    return (
        select(Card.id, Card.kind, Card.profile, Card.title, Card.reason, Card.payload, Card.decided_at)
        .where(Card.account == account, Card.status == "applied", Card.kind != "brief_edit", Card.decided_at.is_not(None))
        .order_by(Card.decided_at.desc(), Card.id)
    )


def cards(app: App, account: str, before: date | None) -> dict:
    """날마다 반영한 합치기·나누기·이름 바꾸기·공용으로 올리기."""
    zone, q = _zone(app), _moves(account)
    with app.db.tx() as s:
        days, more = _days(s, q, Card.decided_at, zone, before, FEW_DAYS)
        rows = s.execute(q.where(*_between(Card.decided_at, days[-1], days[0], zone))).all() if days else []
    return {
        "days": [{"day": day.isoformat(), "cards": [_move(c) for c in mine]} for day, mine in _by_day(rows, "decided_at", zone)],
        "next_before": more and more.isoformat(),
    }


def _move(c: Row) -> dict:
    """카드 하나를 '무엇이 무엇으로'로 줄인다. 본문이 든 payload는 보내지 않는다."""
    p = c.payload
    source = p.get("source") or p.get("page") or {}
    if c.kind == "page_merge":
        targets = [_ref(p.get("target") or {}, None if p.get("target_profile") == "shared" else c.profile)]
    elif c.kind == "page_split":
        targets = [_ref(n, c.profile) for n in p.get("new_pages") or []]
    elif c.kind == "page_edit":
        renamed = {
            "type": p.get("new_type") or source.get("type"),
            "slug": p.get("new_slug") or source.get("slug"),
            "title": p.get("title"),
        }
        targets = [_ref(renamed, c.profile)]
    else:  # promote_shared: 이름은 그대로이고 칸만 공용이 된다
        targets = [_ref(source, None)]
    return {"id": str(c.id), "kind": c.kind, "at": c.decided_at, "reason": c.reason, "source": _ref(source, c.profile), "targets": targets}


def _ref(page: dict, profile: str | None) -> dict:
    return {"type": page.get("type"), "slug": page.get("slug"), "title": page.get("title"), "profile": profile}


# ── 브리프 ──


def _brief_edits(account: str) -> Select:
    """드림이 쓴 브리프 판과 바로 앞 판의 글 (새것부터). 사람이나 에이전트가 직접 고친 카드에는 run_id가 없다."""
    prev = aliased(Brief)
    # 가리기가 판 번호를 올려 두어 번호가 건너뛸 수 있다. 하나 앞이 아니라 그보다 낮은 가장 가까운 판과 견준다
    before = (
        select(prev.body)
        .where(prev.account == Brief.account, prev.scope == Brief.scope, prev.version < Brief.version)
        .order_by(prev.version.desc())
        .limit(1)
        .scalar_subquery()
    )
    return (
        select(Brief.id, Brief.scope, Brief.version, Brief.body, Brief.approved_at, Card.reason, before.label("before"))
        .join(Card, Card.id == Brief.card_id)
        .where(Brief.account == account, Brief.scope.not_in(LEGACY), Card.run_id.is_not(None))
        .order_by(Brief.approved_at.desc(), Brief.id.desc())
    )


def _brief_lines(b: Row) -> list[LineChange]:
    """더하고 빼고 고친 줄. 구역 제목('## 선호')은 줄이 생기고 없어질 때 따라 바뀔 뿐이라 뺀다."""
    return [x for x in changed_lines(b.before or "", b.body) if not (x["after"] or x["before"] or "").startswith("#")]


def briefs(app: App, account: str, before: date | None) -> dict:
    """날마다 드림이 고친 브리프: 어느 칸에서 어떤 줄을 더하고 뺐나."""
    zone, q = _zone(app), _brief_edits(account)
    with app.db.tx() as s:
        days, more = _days(s, q, Brief.approved_at, zone, before, FEW_DAYS)
        rows = s.execute(q.where(*_between(Brief.approved_at, days[-1], days[0], zone))).all() if days else []
    return {
        "days": [
            {
                "day": day.isoformat(),
                "briefs": [
                    {"id": b.id, "scope": b.scope, "version": b.version, "at": b.approved_at, "reason": b.reason, "lines": _brief_lines(b)}
                    for b in mine
                ],
            }
            for day, mine in _by_day(rows, "approved_at", zone)
        ],
        "next_before": more and more.isoformat(),
    }


# ── 못 넣은 노트 ──


def _held(account: str) -> Select:
    """드림이 읽고도 페이지에 넣지 못한 노트 (새 노트부터). 옮겨 온 기억(legacy)은 드림이 읽으려던 것이 아니라 뺀다."""
    M, about = EpisodeMark, aliased(Page)
    return (
        select(
            *_note_columns(),
            M.marked_at,
            M.tries,
            M.reason,
            marks.closed().label("closed"),
            func.coalesce(marks.soon(), False).label("soon"),
            about.type,
            about.slug,
            about.title,
            about.profile.label("page_profile"),
        )
        .join(M, M.episode_id == Episode.id)
        .outerjoin(about, about.id == M.about_page_id)
        .where(Episode.account == account, Episode.kind != "legacy", M.outcome == "held")
        .order_by(Episode.id.desc())
    )


def held(app: App, account: str, before_id: int | None, limit: int) -> dict:
    """못 넣은 노트와 까닭, 다시 읽는 때.

    reread: next_dream(다음 드림이 바로) · after(reread_at 뒤의 드림이) · never(limit번 보류되어 더는 읽지 않는다)."""
    q = _held(account)
    if before_id is not None:
        q = q.where(Episode.id < before_id)
    with app.db.tx() as s:
        rows = s.execute(q.limit(limit + 1)).all()
    out = []
    for r in rows[:limit]:
        reread = "never" if r.closed else "next_dream" if r.soon else "after"
        out.append(
            {
                **_note(r),
                "reason": r.reason,
                "tries": r.tries,
                "held_at": r.marked_at,
                "reread": reread,
                "reread_at": r.marked_at + marks.HELD_WAIT if reread == "after" else None,
                "page": {"type": r.type, "slug": r.slug, "title": r.title, "profile": r.page_profile} if r.slug else None,
            }
        )
    return {"limit": marks.HELD_LIMIT, "notes": out, "next_before_id": out[-1]["id"] if len(rows) > limit else None}
