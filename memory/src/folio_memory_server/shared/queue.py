"""작업 큐 넣기. 같은 dedupe_key가 대기 중이면 합치고, 거듭 실패한 작업은 쉬었다가 다시 넣는다."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Job

COOLDOWN_FIRST = timedelta(hours=1)
COOLDOWN_MAX = timedelta(days=1)


def _cooldown(s: Session, dedupe_key: str) -> datetime | None:
    """마지막 성공 뒤로 시도를 다 쓰고 실패(failed)한 작업이 있으면 다시 돌려도 되는 시각.

    예약은 할 일이 남아 있는 한 같은 작업을 계속 넣는다. 늘 실패하는 입력이면 유료 호출이 끝없이 나가므로
    1시간부터 두 배씩, 하루까지 쉰다. 다른 작업에 자리를 내준 done(last_error 있음)은 성공으로 치지 않는다.
    """
    last_ok = select(func.coalesce(func.max(Job.id), 0)).where(Job.dedupe_key == dedupe_key, Job.status == "done", Job.last_error.is_(None))
    n, last = s.execute(
        select(func.count(), func.max(Job.finished_at)).where(
            Job.dedupe_key == dedupe_key, Job.status == "failed", Job.id > last_ok.scalar_subquery()
        )
    ).one()
    if not n:
        return None
    return last + min(COOLDOWN_FIRST * 2 ** min(n - 1, 10), COOLDOWN_MAX)


def enqueue(
    s: Session,
    account: str,
    kind: str,
    payload: dict[str, Any],
    dedupe_key: str | None,
    delay_seconds: float = 0,
    push_later: bool = False,
    pull_earlier: bool = False,
    after_success: bool = False,
) -> None:
    """같은 dedupe_key가 대기 중이면 새로 만들지 않는다. push_later면 실행 시각을 뒤로 미루고, pull_earlier면 앞당긴다.

    실패해서 쉬는 중인 작업(attempts > 0)은 앞당기지 않는다. 대화가 이어질 때마다 다시 돌아 시도를 다 써 버리지 않게 한다.

    after_success: 방금 성공한 작업이 이어서 거는 것. 그 작업은 아직 running이라 옛 실패가 남아 보이지만 쉬지 않는다.
    사람이 단추로 시킨 것도 이렇게 건다: 기다리는 사람이 있으니 쉬는 중이어도 바로 돈다."""
    run_after = func.now() + timedelta(seconds=delay_seconds)
    until = _cooldown(s, dedupe_key) if dedupe_key and not after_success else None
    if until is not None:
        run_after = func.greatest(run_after, until)
    stmt = insert(Job).values(account=account, kind=kind, payload=payload, dedupe_key=dedupe_key, run_after=run_after)
    # 부분 유일 색인(where status='queued')을 찾으려면 조건이 바인드 변수가 아니라 상수여야 한다.
    # 바인드 변수면 같은 문장을 6번째 실행할 때부터(일반 실행 계획) "no unique constraint matching ON CONFLICT" 오류가 난다.
    where = text("status = 'queued'")
    if push_later:
        stmt = stmt.on_conflict_do_update(
            index_elements=[Job.dedupe_key], index_where=where, set_={"run_after": func.greatest(Job.run_after, stmt.excluded.run_after)}
        )
    elif pull_earlier:
        sooner = case((Job.attempts == 0, func.least(Job.run_after, stmt.excluded.run_after)), else_=Job.run_after)
        stmt = stmt.on_conflict_do_update(index_elements=[Job.dedupe_key], index_where=where, set_={"run_after": sooner})
    else:
        stmt = stmt.on_conflict_do_nothing(index_elements=[Job.dedupe_key], index_where=where)
    s.execute(stmt)
