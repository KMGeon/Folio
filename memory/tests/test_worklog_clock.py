"""한 일의 시각 계산: 하루는 새벽 4시에 바뀌고, 조용한 틈은 빼고, 겹친 시간은 한 번만 센다."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import DateTime, cast, func, select
from sqlalchemy.dialects.postgresql import ARRAY

from folio_memory_server.db.models import RawLine
from folio_memory_server.worklog import clock

KST = ZoneInfo("Asia/Seoul")
NEW_YORK = ZoneInfo("America/New_York")


def _at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 12, 30, hour, minute, second, tzinfo=KST)


def _every(minutes: int, start: datetime, end: datetime) -> list[datetime]:
    return [start + timedelta(minutes=m) for m in range(0, int((end - start).total_seconds() // 60) + 1, minutes)]


def _sql_days(app, times: list[datetime], zone: str) -> list[tuple[datetime, date]]:
    """DB가 저마다 며칠로 치는지."""
    at = func.unnest(cast(times, ARRAY(DateTime(timezone=True)))).column_valued("at")
    with app.db.tx() as s:
        return [(t, d) for t, d in s.execute(select(at, clock.day_of(at, zone)))]


def test_day_turns_at_four(app):
    before, after = _at(3, 59, 59), _at(4)
    assert clock.today(KST, before) == date(2026, 12, 29)
    assert clock.today(KST, after) == date(2026, 12, 30)
    assert clock.day_range(date(2026, 12, 30), KST) == (after, datetime(2026, 12, 31, 4, tzinfo=KST))
    start, end = clock.day_range(date(2026, 12, 29), KST)
    assert start <= before < end == after

    with app.db.tx() as s:  # ts가 없는 줄은 받은 때로 친다
        for uid, ts, received_at in (
            ("ts-before", before, after),
            ("ts-after", after, before),
            ("got-before", None, before),
            ("got-after", None, after),
        ):
            line = {"line_uuid": uid, "ts": ts, "received_at": received_at}
            s.add(RawLine(account="acct", profile="personal", session_id="s", role="user", text="줄", **line))
    with app.db.tx() as s:
        days = {uid: day for uid, day in s.execute(select(RawLine.line_uuid, clock.day_of(clock.line_when(), "Asia/Seoul")))}
    assert days == {
        "ts-before": date(2026, 12, 29),
        "ts-after": date(2026, 12, 30),
        "got-before": date(2026, 12, 29),
        "got-after": date(2026, 12, 30),
    }


@pytest.mark.parametrize(
    ("name", "changes"),
    [
        ("Asia/Seoul", [date(2026, 12, 30)]),
        ("America/New_York", [date(2026, 3, 8), date(2026, 11, 1)]),
        ("Europe/Athens", [date(2026, 3, 29), date(2026, 10, 25)]),  # 시계가 바로 4시를 건드리는 곳: 3시가 4시로, 4시가 3시로
    ],
)
def test_sql_and_python_cut_the_same_day(app, name, changes):
    zone = ZoneInfo(name)
    times = []
    for change in changes:
        noon = datetime(change.year, change.month, change.day, 12, tzinfo=UTC)
        times += _every(15, noon - timedelta(days=2), noon + timedelta(days=2))
        for day in (change - timedelta(days=1), change, change + timedelta(days=1)):
            start, end = clock.day_range(day, zone)
            times += [t.astimezone(UTC) + timedelta(seconds=s) for t in (start, end) for s in (-1, 0, 1)]
    found = _sql_days(app, times, name)
    assert len(found) == len(times)
    for when, day in found:
        start, end = clock.day_range(day, zone)
        assert start.astimezone(UTC) <= when.astimezone(UTC) < end.astimezone(UTC), (when, day)
        assert clock.today(zone, when) == day


def test_a_day_with_a_clock_change_is_not_24_hours():
    def hours(day: date) -> float:
        start, end = clock.day_range(day, NEW_YORK)
        return (end.astimezone(UTC) - start.astimezone(UTC)).total_seconds() / 3600

    assert [hours(date(2026, 3, d)) for d in (6, 7, 8)] == [24, 23, 24]  # 3월 8일 새벽 2시는 아직 7일이다
    assert [hours(date(2026, 10, 30)), hours(date(2026, 10, 31)), hours(date(2026, 11, 1))] == [24, 25, 24]


def test_week_starts_on_monday():
    assert [clock.week_of(date(2026, 12, d)) for d in (27, 28, 31)] == [date(2026, 12, 21), date(2026, 12, 28), date(2026, 12, 28)]
    assert clock.week_of(date(2027, 1, 3)) == date(2026, 12, 28)


def test_overlap_is_counted_once():
    first = clock.blocks(_every(10, _at(10), _at(12)))
    second = clock.blocks(_every(10, _at(11), _at(13)))
    assert clock.minutes(first) == clock.minutes(second) == 120
    assert clock.union(first + second) == [(_at(10), _at(13))]
    assert clock.minutes(clock.union(first + second)) == 180


def test_quiet_gap_is_left_out():
    split = clock.blocks([_at(9, 51), _at(9), _at(9, 10), _at(9, 41)])  # 차례가 섞여 와도 된다
    assert split == [(_at(9), _at(9, 10)), (_at(9, 41), _at(9, 51))]
    assert clock.minutes(split) == 20
    kept = clock.blocks([_at(9), _at(9, 10), _at(9, 40)])
    assert kept == [(_at(9), _at(9, 40))]
    assert clock.minutes(kept) == 40


def test_minutes_of_short_blocks():
    assert clock.blocks([]) == [] and clock.minutes([]) == 0
    assert clock.minutes(clock.blocks([_at(9)])) == 1  # 줄 하나
    assert clock.minutes([(_at(9), _at(9, 2, 29))]) == 2
    assert clock.minutes([(_at(9), _at(9, 2, 30))]) == 3


def test_join_closes_short_gaps_but_union_keeps_them():
    """한 일 하나의 조각들은 30분 이하의 틈을 잇고, 하루의 합계는 틈을 메우지 않는다."""
    first, second, far = [(_at(9), _at(10))], [(_at(10, 30), _at(11))], [(_at(11, 31), _at(12))]
    assert clock.join([far, first, second]) == [(_at(9), _at(11)), (_at(11, 31), _at(12))]
    assert clock.union(far + first + second) == first + second + far
    assert clock.union([*first, (_at(10), _at(10, 20)), (_at(9, 10), _at(9, 20))]) == [(_at(9), _at(10, 20))]  # 맞닿은 것, 안에 든 것


def test_blocks_measure_real_time_when_the_clock_goes_back():
    """DB가 서머타임이 있는 시간대로 시각을 돌려줘도 벽시계가 아니라 실제로 흐른 시간을 잰다."""
    first = datetime(2026, 11, 1, 1, 50, tzinfo=NEW_YORK)
    later = datetime(2026, 11, 1, 1, 10, tzinfo=NEW_YORK, fold=1)  # 시계가 되돌아간 뒤: 실제로는 20분 뒤다
    assert clock.minutes(clock.blocks([later, first])) == 20
