"""홈 화면의 하루: AI가 쓰는 스탠드업과 시간대별 기억 수. 날짜는 설정한 시간대(MEMORY_TIMEZONE)로 자른다."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Episode, Standup, UsageRow
from folio_memory_server.providers.llm.schemas import StandupOutput
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App

MAX_NOTES = 300  # 한 칸(어제·오늘)에 AI가 읽는 노트 수 상한 (최근 것부터)
NO_AGENT = "(이름 없음)"

Span = Literal["today", "7d", "30d", "all"]
MAX_DAY_BARS = 62  # 전체 기간이 이보다 길면 달로 묶는다


def today(app: App) -> date:
    return datetime.now(ZoneInfo(app.settings.timezone)).date()


def day_range(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """그날의 시작과 끝. 서머타임이 바뀌는 날은 24시간이 아니다."""
    return datetime.combine(day, time.min, zone), datetime.combine(day + timedelta(days=1), time.min, zone)


def _when():
    return func.coalesce(Episode.occurred_at, Episode.received_at)


def _kept(account: str, profile: str | None) -> list[Any]:
    """가리지 않은 모든 기억 (옮겨 온 기억도)."""
    return [Episode.account == account, Episode.redacted_at.is_(None)] + ([Episode.profile == profile] if profile else [])


def _scope(account: str, profile: str | None) -> list[Any]:
    return [*_kept(account, profile), Episode.kind != "legacy"]


def notes_between(s: Session, account: str, profile: str | None, start: datetime, end: datetime, zone: ZoneInfo) -> list[dict]:
    when = _when()
    rows = s.execute(
        select(Episode.id, Episode.agent, Episode.repo, Episode.body, when.label("at"))
        .where(*_scope(account, profile), when >= start, when < end)
        .order_by(when.desc())
        .limit(MAX_NOTES)
    ).mappings()
    out = [{**r, "at": r["at"].astimezone(zone).strftime("%H:%M")} for r in rows]
    return out[::-1]  # 오래된 것부터 읽힌다


def _row(s: Session, account: str, profile: str | None, day: date) -> Standup | None:
    prof = Standup.profile == profile if profile else Standup.profile.is_(None)
    return s.scalar(select(Standup).where(Standup.account == account, prof, Standup.day == day))


def to_out(st: Standup | None) -> dict | None:
    if st is None:
        return None
    return {
        "day": st.day.isoformat(),
        "yesterday": st.body.get("yesterday", []),
        "today": st.body.get("today", []),
        "blockers": st.body.get("blockers", []),
        "episodes_read": st.episodes_read,
        "model": st.model,
        "generated_at": st.generated_at,
        "edited_at": st.edited_at,
    }


def get(app: App, account: str, profile: str | None, day: date) -> dict | None:
    with app.db.tx() as s:
        return to_out(_row(s, account, profile, day))


def generate(app: App, account: str, profile: str | None, day: date) -> dict:
    """어제·오늘 노트와 지난 스탠드업으로 새로 쓴다. 이미 있으면 덮어쓴다 (사람이 고친 것도)."""
    zone = ZoneInfo(app.settings.timezone)
    y_start, y_end = day_range(day - timedelta(days=1), zone)
    with app.db.tx() as s:
        yesterday = notes_between(s, account, profile, y_start, y_end, zone)
        today = notes_between(s, account, profile, *day_range(day, zone), zone)
        prev = s.scalar(
            select(Standup)
            .where(Standup.account == account, Standup.profile == profile if profile else Standup.profile.is_(None), Standup.day < day)
            .order_by(Standup.day.desc())
            .limit(1)
        )
        previous = prev.body if prev else None
    if not yesterday and not today and not previous:  # 쓸 거리가 없으면 돈을 쓰지 않는다 (홈을 처음 연 날)
        out, usage = StandupOutput(yesterday=[], today=[], blockers=[]), None
    else:
        out, usage = app.llm.standup(day.isoformat(), yesterday, today, previous)
    known = {e["id"] for e in yesterday + today}
    body = out.model_dump()
    for section in body.values():
        for it in section:
            it["episode_ids"] = [i for i in it["episode_ids"] if i in known]  # 지어낸 id는 버린다
    model = usage.model if usage else None
    values = {"body": body, "episodes_read": len(known), "model": model, "generated_at": func.now(), "edited_at": None}
    with app.db.tx() as s:
        metering.record_usage(s, usage, account, profile)
        s.execute(
            insert(Standup)
            .values(account=account, profile=profile, day=day, **values)
            .on_conflict_do_update(constraint="memory_standups_day", set_=values)
        )
        return to_out(_row(s, account, profile, day)) or {}


def save(app: App, account: str, profile: str | None, day: date, body: dict) -> dict:
    """사람이 고친 세 칸. 아직 AI가 쓰지 않은 날이면 새로 만든다."""
    values = {"body": body, "edited_at": func.now()}
    with app.db.tx() as s:
        s.execute(
            insert(Standup)
            .values(account=account, profile=profile, day=day, **values)
            .on_conflict_do_update(constraint="memory_standups_day", set_=values)
        )
        return to_out(_row(s, account, profile, day)) or {}


def activity(app: App, account: str, profile: str | None, day: date) -> dict:
    """그날 시간(설정한 시간대)마다 에이전트별로 쌓인 기억 수."""
    name = app.settings.timezone
    start, end = day_range(day, ZoneInfo(name))
    when = _when()
    hour = func.extract("hour", func.timezone(name, when))
    with app.db.tx() as s:
        rows = s.execute(
            select(Episode.agent, hour.label("h"), func.count().label("n"))
            .where(*_scope(account, profile), when >= start, when < end)
            .group_by(Episode.agent, hour)
        ).all()
    hours: dict[str, list[int]] = defaultdict(lambda: [0] * 24)
    for agent, h, n in rows:
        hours[agent or NO_AGENT][int(h)] += n
    agents = sorted(({"agent": a, "hours": v, "total": sum(v)} for a, v in hours.items()), key=lambda r: (-r["total"], r["agent"]))
    return {"day": day.isoformat(), "timezone": name, "agents": agents, "total": sum(a["total"] for a in agents)}


def _buckets(unit: str, first: date, last: date) -> list[str]:
    """빈 칸도 빠지지 않게 처음부터 끝까지의 이름. 시간은 00~23, 날은 YYYY-MM-DD, 달은 YYYY-MM."""
    if unit == "hour":
        return [f"{h:02d}" for h in range(24)]
    if unit == "day":
        return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
    months = range(first.year * 12 + first.month - 1, last.year * 12 + last.month)
    return [f"{m // 12:04d}-{m % 12 + 1:02d}" for m in months]


def trend(app: App, account: str, profile: str | None, span: Span) -> dict:
    """기간 안에 쌓인 기억(에이전트별)과 기억을 찾은 횟수. 막대 하나 = 시간·날·달 (설정한 시간대).

    찾은 횟수는 검색 때마다 한 줄 남는 `recall_embed` 사용량이다. 검색용 AI 없이 낱말로만 찾은 것은 세지 못한다.
    """
    name = app.settings.timezone
    zone = ZoneInfo(name)
    last = today(app)
    when = _when()
    found = [UsageRow.account == account, UsageRow.purpose == "recall_embed"] + ([UsageRow.profile == profile] if profile else [])
    _, end = day_range(last, zone)
    with app.db.tx() as s:
        if span == "all":
            starts = [
                s.scalar(select(func.min(when)).where(*_kept(account, profile))),
                s.scalar(select(func.min(UsageRow.created_at)).where(*found)),
            ]
            first = min([d.astimezone(zone).date() for d in starts if d] + [last])
        else:
            first = last - timedelta(days={"today": 0, "7d": 6, "30d": 29}[span])
        unit = "hour" if span == "today" else "month" if (last - first).days >= MAX_DAY_BARS else "day"
        start, _ = day_range(first, zone)
        shape = {"hour": "HH24", "day": "YYYY-MM-DD", "month": "YYYY-MM"}[unit]
        at = func.to_char(func.timezone(name, when), shape).label("at")
        saved = s.execute(
            select(Episode.agent, at, func.count()).where(*_kept(account, profile), when >= start, when < end).group_by(Episode.agent, at)
        ).all()
        used_at = func.to_char(func.timezone(name, UsageRow.created_at), shape).label("at")
        searched = s.execute(
            select(used_at, func.count()).where(*found, UsageRow.created_at >= start, UsageRow.created_at < end).group_by(used_at)
        ).all()
    buckets = _buckets(unit, first, last)
    index = {b: i for i, b in enumerate(buckets)}
    counts: dict[str, list[int]] = defaultdict(lambda: [0] * len(buckets))
    for agent, b, n in saved:
        counts[agent or NO_AGENT][index[b]] += n
    searches = [0] * len(buckets)
    for b, n in searched:
        searches[index[b]] = n
    agents = sorted(({"agent": a, "counts": v, "total": sum(v)} for a, v in counts.items()), key=lambda r: (-r["total"], r["agent"]))
    return {
        "span": span,
        "unit": unit,
        "timezone": name,
        "buckets": buckets,
        "agents": agents,
        "total": sum(a["total"] for a in agents),
        "searches": searches,
        "searches_total": sum(searches),
    }
