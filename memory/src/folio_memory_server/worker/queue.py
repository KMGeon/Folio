"""작업 큐 넣기. 같은 dedupe_key가 대기 중이면 합친다."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import func, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Job


def enqueue(
    s: Session, account: str, kind: str, payload: dict[str, Any], dedupe_key: str | None, delay_seconds: float = 0, push_later: bool = False
) -> None:
    """같은 dedupe_key가 대기 중이면 새로 만들지 않는다. push_later면 실행 시각을 뒤로 미룬다."""
    stmt = insert(Job).values(
        account=account, kind=kind, payload=payload, dedupe_key=dedupe_key, run_after=func.now() + timedelta(seconds=delay_seconds)
    )
    # 부분 유일 색인(where status='queued')을 찾으려면 조건이 바인드 변수가 아니라 상수여야 한다.
    # 바인드 변수면 같은 문장을 6번째 실행할 때부터(일반 실행 계획) "no unique constraint matching ON CONFLICT" 오류가 난다.
    where = text("status = 'queued'")
    if push_later:
        stmt = stmt.on_conflict_do_update(
            index_elements=[Job.dedupe_key], index_where=where, set_={"run_after": func.greatest(Job.run_after, stmt.excluded.run_after)}
        )
    else:
        stmt = stmt.on_conflict_do_nothing(index_elements=[Job.dedupe_key], index_where=where)
    s.execute(stmt)
