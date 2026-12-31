"""한 일의 예약: 끝난 날과 바뀐 주를 작업자에게 맡긴다."""

from __future__ import annotations

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

from folio_memory_server.db.models import Job, Worklog, WorklogSince
from folio_memory_server.worklog import clock, lines, store

BACK = timedelta(days=7)  # 늦게 올라온 줄을 이만큼 앞의 날까지 저절로 정리한다


def enqueue_due(app) -> int:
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
