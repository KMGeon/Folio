"""세션 원문 줄 쓰기 (덧붙이기만)와, 받은 줄의 추출 예약. 뽑는 일은 extract가 한다."""

from __future__ import annotations

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.config import Settings
from folio_memory_server.db.models import Job, RawLine, SessionExtract
from folio_memory_server.shared import queue as jobs
from folio_memory_server.shared.app import App

LONG_CHARS = 40000  # 주고받은 횟수가 모자라도 안 뽑은 글이 이만큼 쌓이면 뽑는다


def add_lines(app: App, account: str, session_id: str, rows: list[dict], flush: bool = False) -> int:
    """줄을 쓰고 추출을 예약한다. 새로 들어간 줄 수를 돌려준다."""
    with app.db.tx() as s:
        n = 0
        if rows:
            # 같은 (계정, 세션, 줄 uuid)는 한 번만. 들어간 줄만 id가 돌아온다.
            n = len(s.execute(insert(RawLine).values(rows).on_conflict_do_nothing().returning(RawLine.id)).all())
        if n or flush:
            reserve(s, app.settings, account, session_id, flush=flush)
    return n


def extract_key(account: str, session_id: str) -> str:
    return f"extract:{account}:{session_id}"


def reserve(s: Session, settings: Settings, account: str, session_id: str, flush: bool = False) -> None:
    """줄을 받은 세션의 추출을 예약한다. 충분히 쌓였거나 flush면 지금, 아니면 조용해진 뒤 (줄이 더 오면 미룬다)."""
    L, X = RawLine, SessionExtract
    through = select(X.through_line_id).where(X.account == account, X.session_id == session_id).scalar_subquery()
    waiting, turns, chars = s.execute(
        select(func.count(), func.count().filter(L.role == "user"), func.coalesce(func.sum(func.length(L.text)), 0)).where(
            L.account == account, L.session_id == session_id, L.id > func.coalesce(through, 0), L.redacted_at.is_(None)
        )
    ).one()
    if not waiting:
        return
    every = settings.extract_every_turns
    due = flush
    if not due and every and (turns >= every or chars >= min(LONG_CHARS, settings.extract_input_chars)):
        # 지금 뽑는 중이면 그 작업이 새 줄까지 가져간다. 또 걸면 한두 줄짜리 추출이 뒤따른다
        due = not s.scalar(select(exists().where(Job.dedupe_key == extract_key(account, session_id), Job.status == "running")))
    jobs.enqueue(
        s,
        account,
        "extract",
        {"session_id": session_id},
        extract_key(account, session_id),
        0 if due else settings.extract_quiet_seconds,
        push_later=not due,
        pull_earlier=due,
    )
