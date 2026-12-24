"""홈 화면의 하루: AI가 쓰는 스탠드업과 시간대별 기억 수. 날짜는 서울 시간(KST)으로 자른다."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.admin import metering
from folio_memory_server.db.models import Episode, Standup
from folio_memory_server.providers.llm.schemas import StandupOutput

KST = ZoneInfo("Asia/Seoul")
MAX_NOTES = 300  # 한 칸(어제·오늘)에 AI가 읽는 노트 수 상한 (최근 것부터)
NO_AGENT = "(이름 없음)"


def today_kst() -> date:
    return datetime.now(KST).date()


def day_range(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, KST)
    return start, start + timedelta(days=1)


def _when():
    return func.coalesce(Episode.occurred_at, Episode.received_at)


def _scope(account: str, profile: str | None) -> list[Any]:
    return [Episode.account == account, Episode.redacted_at.is_(None), Episode.kind != "legacy"] + (
        [Episode.profile == profile] if profile else []
    )


def notes_between(s: Session, account: str, profile: str | None, start: datetime, end: datetime) -> list[dict]:
    when = _when()
    rows = s.execute(
        select(Episode.id, Episode.agent, Episode.repo, Episode.body, when.label("at"))
        .where(*_scope(account, profile), when >= start, when < end)
        .order_by(when.desc())
        .limit(MAX_NOTES)
    ).mappings()
    out = [{**r, "at": r["at"].astimezone(KST).strftime("%H:%M")} for r in rows]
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


def get(app, account: str, profile: str | None, day: date) -> dict | None:
    with app.db.tx() as s:
        return to_out(_row(s, account, profile, day))


def generate(app, account: str, profile: str | None, day: date) -> dict:
    """어제·오늘 노트와 지난 스탠드업으로 새로 쓴다. 이미 있으면 덮어쓴다 (사람이 고친 것도)."""
    y_start, y_end = day_range(day - timedelta(days=1))
    with app.db.tx() as s:
        yesterday = notes_between(s, account, profile, y_start, y_end)
        today = notes_between(s, account, profile, y_end, y_end + timedelta(days=1))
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


def save(app, account: str, profile: str | None, day: date, body: dict) -> dict:
    """사람이 고친 세 칸. 아직 AI가 쓰지 않은 날이면 새로 만든다."""
    values = {"body": body, "edited_at": func.now()}
    with app.db.tx() as s:
        s.execute(
            insert(Standup)
            .values(account=account, profile=profile, day=day, **values)
            .on_conflict_do_update(constraint="memory_standups_day", set_=values)
        )
        return to_out(_row(s, account, profile, day)) or {}


def activity(app, account: str, profile: str | None, day: date) -> dict:
    """그날 시간(KST)마다 에이전트별로 쌓인 기억 수."""
    start, end = day_range(day)
    when = _when()
    hour = func.extract("hour", func.timezone("Asia/Seoul", when))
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
    return {"day": day.isoformat(), "timezone": "Asia/Seoul", "agents": agents, "total": sum(a["total"] for a in agents)}
