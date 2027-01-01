"""사용량 화면이 읽는 수: AI 호출과 그 비용, 에이전트마다 기억을 쓰는 모습 (CONTRACTS §3 "사용량"). 읽기만 한다."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Float, Integer, and_, case, cast, func, null, or_, select
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Episode, EpisodeMark, Job, RawLine, Recall, UsageRow
from folio_memory_server.providers.prices import PRICES, Long, Price
from folio_memory_server.shared.app import App

TOP_REPOS = 8
PER = 1_000_000  # 단가는 100만 토큰에 붙는다


def _priced(s: Session, where: list[Any]) -> dict[str, Price]:
    """이 기간에 부른 모델 이름 → 단가. 이름은 몇 개뿐이라 여기서 한 번만 푼다 (줄마다 정규식으로 풀면 그것이 화면 시간의 대부분이다)."""
    names = s.scalars(select(UsageRow.model).where(*where).distinct())
    # 날짜가 붙은 이름 (claude-haiku-4-5-20251001)도 같은 모델이다
    return {n: price for n in names if (price := PRICES.get(re.sub(r"-[0-9]{8}$", "", n)))}


def _rate(prices: dict[str, Price], kind: str) -> ColumnElement[Any]:
    """그 줄의 모델에 맞는 단가. kind: input · output · cache_read · cache_write. 단가를 모르는 모델은 null이다."""
    U = UsageRow

    def pick(price: Price | Long) -> float:
        rate = getattr(price, kind)
        return price.input if rate is None else rate  # 캐시 단가가 없는 모델은 보통 입력 단가로 센다

    rates = []
    for name, price in prices.items():
        if price.long:
            rates.append((and_(U.model == name, U.input_tokens > price.long.over), pick(price.long)))
        rates.append((U.model == name, pick(price)))
    return cast(case(*rates, else_=None) if rates else null(), Float)


def _usd(side: str, prices: dict[str, Price]) -> ColumnElement[Any]:
    """호출마다의 비용을 더한 것. 단가를 모르는 모델은 null이다.

    입력은 셋으로 나눠 센다: 캐시에서 읽은 토큰, 캐시에 쓴 토큰, 나머지. input_tokens는 셋을 더한 전체다."""
    U = UsageRow
    if side == "output":
        return func.sum(U.output_tokens * _rate(prices, "output")) / PER
    plain = U.input_tokens - U.cache_read_tokens - U.cache_write_tokens
    cost = (
        plain * _rate(prices, "input")
        + U.cache_read_tokens * _rate(prices, "cache_read")
        + U.cache_write_tokens * _rate(prices, "cache_write")
    )
    return func.sum(cost) / PER


def _start(zone: ZoneInfo, days: int) -> datetime:
    """오늘을 포함해 days일의 시작."""
    return datetime.combine(datetime.now(zone).date() - timedelta(days=days - 1), time.min, zone)


def _day(zone: ZoneInfo, at: Any) -> ColumnElement[str]:
    return func.to_char(func.timezone(zone.key, at), "YYYY-MM-DD")


def usage(app: App, account: str, days: int, lock: str | None = None) -> dict:
    """날짜·모델·쓰임별 AI 사용량과 비용, 작업 상태별 개수. lock: 잠긴 키의 profile."""
    U = UsageRow
    zone = ZoneInfo(app.settings.timezone)
    # 하루는 설정한 시간대로 자른다 (홈의 활동·스탠드업과 같은 날)
    day = _day(zone, U.created_at).label("day")
    mine, start = or_(U.account == account, U.account.is_(None)), _start(zone, days)
    calls = func.count().label("calls")
    with app.db.tx() as s:
        prices = _priced(s, [mine, U.created_at >= start])
        rows = [
            dict(r)
            for r in s.execute(
                select(
                    day,
                    U.provider,
                    U.model,
                    U.purpose,
                    calls,
                    func.sum(U.input_tokens).label("input_tokens"),
                    func.sum(U.output_tokens).label("output_tokens"),
                    func.sum(U.cache_read_tokens).label("cache_read_tokens"),
                    func.sum(U.cache_write_tokens).label("cache_write_tokens"),
                    func.sum(cast(U.rate_limited, Integer)).label("rate_limited"),
                    func.round(func.avg(U.latency_ms)).label("avg_latency_ms"),
                    _usd("input", prices).label("input_usd"),
                    _usd("output", prices).label("output_usd"),
                )
                .where(mine, U.created_at >= start)
                .group_by(day, U.provider, U.model, U.purpose)
                .order_by(day.desc(), U.provider, U.model, U.purpose)
            ).mappings()
        ]
        first = s.scalar(select(func.min(U.created_at)).where(mine))
        usd = (_usd("input", prices) + _usd("output", prices)).label("usd")
        dreams = [
            dict(r)
            for r in s.execute(
                select(U.profile, calls, usd)
                .where(U.account == account, U.purpose == "dream", U.profile.is_not(None), U.created_at >= start)
                .where(*([U.profile == lock] if lock else []))
                .group_by(U.profile)
                .order_by(usd.desc().nulls_last(), U.profile)
            ).mappings()
        ]
        job_rows = [
            dict(r)
            for r in s.execute(
                select(Job.kind, Job.status, func.count().label("n"))
                .where(Job.account == account)
                .group_by(Job.kind, Job.status)
                .order_by(Job.kind, Job.status)
            ).mappings()
        ]
    return {
        "usage": rows,
        "jobs": job_rows,
        "first_day": first.astimezone(zone).date().isoformat() if first else None,
        "dream_by_profile": dreams,
    }


def _blank(agent: str | None, days: int) -> dict:
    return {
        "agent": agent,
        "tools": [],
        "recalls": [0] * days,
        "recalls_auto": 0,
        "recalls_found": 0,
        "saved": [0] * days,
        "sessions": [0] * days,
        "sessions_total": 0,
        "hours": [0] * 24,
        "notes": {"used": 0, "kept": 0, "held": 0, "unread": 0},
        "repos": [],
    }


class _Table:
    """센 줄을 에이전트마다 모은다. 없던 이름은 0으로 채운 줄에서 시작한다."""

    def __init__(self, days: list[str]):
        self._at = {d: i for i, d in enumerate(days)}
        self._rows: dict[str | None, dict] = {}

    def of(self, agent: str | None) -> dict:
        return self._rows.setdefault(agent, _blank(agent, len(self._at)))

    def put_days(self, key: str, rows: Iterable[Any]) -> None:
        for agent, day, n in rows:
            self.of(agent)[key][self._at[day]] += n

    def rows(self) -> list[dict]:
        """일을 많이 한 순서. 이름 없는 요청은 끝에."""

        def order(r: dict):
            return (r["agent"] is None, -(sum(r["recalls"]) + sum(r["saved"])), r["agent"] or "")

        return sorted(self._rows.values(), key=order)


def _days_from(s: Session, zone: ZoneInfo, start: datetime, firsts: list[Any]) -> tuple[list[str], datetime]:
    """기간의 날들. 첫 자취보다 앞선 날은 뺀다."""
    today = datetime.now(zone).date()
    seen = [at.astimezone(zone).date() for q in firsts if (at := s.scalar(q))]
    first: date = max(start.date(), min([*seen, today]))
    days = [(first + timedelta(days=i)).isoformat() for i in range((today - first).days + 1)]
    return days, datetime.combine(first, time.min, zone)


def agents(app: App, account: str, days: int, lock: str | None = None) -> dict:
    """에이전트마다: 찾기, 남긴 기억과 그 행방, 대화, 일하는 시간, 저장소. lock: 잠긴 키의 profile."""
    zone = ZoneInfo(app.settings.timezone)
    end = datetime.combine(datetime.now(zone).date() + timedelta(days=1), time.min, zone)

    def scope(model: type[Episode] | type[Recall] | type[RawLine]) -> list[Any]:
        return [model.account == account] + ([model.profile == lock] if lock else [])

    # 옮겨 온 기억(legacy)은 그 에이전트가 한 일이 아니다
    notes = [*scope(Episode), Episode.kind != "legacy", Episode.redacted_at.is_(None)]
    found, lines = scope(Recall), scope(RawLine)
    note_at, line_at = func.coalesce(Episode.occurred_at, Episode.received_at), func.coalesce(RawLine.ts, RawLine.received_at)
    n = func.count()
    with app.db.tx() as s:
        since = select(func.min(Recall.created_at)).where(*found)
        firsts = [since, select(func.min(note_at)).where(*notes), select(func.min(line_at)).where(*lines)]
        names, start = _days_from(s, zone, _start(zone, days), firsts)
        notes += [note_at >= start, note_at < end]
        found += [Recall.created_at >= start, Recall.created_at < end]
        lines += [line_at >= start, line_at < end]
        t = _Table(names)

        for key, model, at, where, what in (
            ("recalls", Recall, Recall.created_at, found, n),
            ("saved", Episode, note_at, notes, n),
            ("sessions", RawLine, line_at, lines, func.count(RawLine.session_id.distinct())),
        ):
            day = _day(zone, at).label("day")
            t.put_days(key, s.execute(select(model.agent, day, what).where(*where).group_by(model.agent, day)))
        for agent, total in s.execute(
            select(RawLine.agent, func.count(RawLine.session_id.distinct())).where(*lines).group_by(RawLine.agent)
        ):
            t.of(agent)["sessions_total"] = total
        for agent, auto, hit in s.execute(
            select(Recall.agent, n.filter(Recall.auto), n.filter(Recall.hits > 0)).where(*found).group_by(Recall.agent)
        ):
            t.of(agent).update(recalls_auto=auto, recalls_found=hit)

        for model, at, where in ((Recall, Recall.created_at, found), (Episode, note_at, notes)):
            hour = cast(func.extract("hour", func.timezone(zone.key, at)), Integer).label("hour")
            for agent, h, count in s.execute(select(model.agent, hour, n).where(*where).group_by(model.agent, hour)):
                t.of(agent)["hours"][h] += count

        # 한 노트는 여러 페이지에 들어갈 수 있다. 하나라도 들어갔으면 used다 (글자 차례로 used > kept > held)
        marks = select(EpisodeMark.episode_id, func.max(EpisodeMark.outcome).label("outcome")).group_by(EpisodeMark.episode_id).subquery()
        fate = func.coalesce(marks.c.outcome, "unread").label("fate")
        fates = select(Episode.agent, fate, n).outerjoin(marks, marks.c.episode_id == Episode.id).where(*notes)
        for agent, outcome, count in s.execute(fates.group_by(Episode.agent, fate)):
            t.of(agent)["notes"][outcome] = count

        tools: dict[str | None, dict[str, int]] = {}
        for model, where in ((Recall, found), (Episode, notes)):
            named = select(model.agent, model.tool, n).where(*where, model.tool.is_not(None)).group_by(model.agent, model.tool)
            for agent, tool, count in s.execute(named):
                assert tool is not None  # 위의 조건이 빈 값을 거른다
                mine = tools.setdefault(agent, {})
                mine[tool] = mine.get(tool, 0) + count
        for agent, mine in tools.items():
            t.of(agent)["tools"] = sorted(mine, key=lambda k, m=mine: (-m[k], k))

        for agent, repo, count in s.execute(
            select(Episode.agent, Episode.repo, n)
            .where(*notes, Episode.repo.is_not(None))
            .group_by(Episode.agent, Episode.repo)
            .order_by(n.desc(), Episode.repo)
        ):
            repos = t.of(agent)["repos"]
            if len(repos) < TOP_REPOS:
                repos.append({"repo": repo, "n": count})
        began = s.scalar(since)
    return {
        "timezone": zone.key,
        "days": names,
        "recalls_since": began.astimezone(zone).date().isoformat() if began else None,
        "agents": t.rows(),
    }
