"""하루의 경계(새벽 4시)와 걸린 시간. 시각은 AI가 아니라 근거 줄에서 여기 코드가 정한다. DB에 붙지 않는다."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from itertools import chain
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Date, DateTime, cast, func

from folio_memory_server.db.models import RawLine

DAY_STARTS = time(4)  # 하루가 바뀌는 때 (설정한 시간대)
_SHIFT = timedelta(hours=DAY_STARTS.hour)
QUIET = timedelta(minutes=30)  # 이보다 오래 조용하면 일이 끊긴 것으로 본다

Block = tuple[datetime, datetime]  # 이어서 일한 묶음의 처음과 끝


def today(zone: ZoneInfo, now: datetime | None = None) -> date:
    return ((now or datetime.now(UTC)).astimezone(zone) - _SHIFT).date()


def day_range(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """그날의 시작과 끝. 서머타임이 바뀌는 날은 24시간이 아니다."""
    return datetime.combine(day, DAY_STARTS, zone), datetime.combine(day + timedelta(days=1), DAY_STARTS, zone)


def day_of(when: ColumnElement[datetime], tz_name: str) -> ColumnElement[date]:
    """그 시각이 든 날 (SQL 식). day_range와 같은 날을 가리킨다."""
    return cast(func.timezone(tz_name, when, type_=DateTime()) - _SHIFT, Date)


def line_when() -> ColumnElement[datetime]:
    """줄의 시각 (SQL 식). 색인 memory_raw_lines_when과 같은 식이라야 색인을 쓴다."""
    return func.coalesce(RawLine.ts, RawLine.received_at)


def week_of(day: date) -> date:
    """그날이 든 주의 월요일."""
    return day - timedelta(days=day.weekday())


def _merge(found: Iterable[Block], gap: timedelta) -> list[Block]:
    """gap보다 넓게 벌어진 곳에서만 끊는다. 시간대가 같은 두 시각의 뺄셈은 벽시계로 재므로 UTC로 맞춘 뒤 잰다."""
    out: list[Block] = []
    for start, end in sorted((a.astimezone(UTC), b.astimezone(UTC)) for a, b in found):
        if out and start - out[-1][1] <= gap:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def blocks(times: Iterable[datetime]) -> list[Block]:
    """근거 줄의 시각들 → 이어서 일한 묶음. 30분 넘게 조용하면 끊는다."""
    return _merge(((t, t) for t in times), QUIET)


def join(groups: Iterable[list[Block]]) -> list[Block]:
    """한 일 하나를 이루는 조각들의 묶음. 30분 이하의 틈은 잇는다."""
    return _merge(chain.from_iterable(groups), QUIET)


def union(blocks: Iterable[Block]) -> list[Block]:
    """여러 일이 겹친 시간을 한 번만 세게 합친다. 틈은 메우지 않는다."""
    return _merge(blocks, timedelta(0))


def minutes(blocks: list[Block]) -> int:
    """묶음 길이의 합(분). 겹친 묶음은 union을 거쳐 넘긴다. 줄이 하나뿐이어도 1분으로 친다."""
    if not blocks:
        return 0
    total = sum((end - start for start, end in blocks), timedelta(0))
    return max(1, (total + timedelta(seconds=30)) // timedelta(minutes=1))
