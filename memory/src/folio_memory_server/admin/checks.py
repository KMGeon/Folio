"""점검: Folio가 지금 제 일을 하고 있나 (CONTRACTS §3 /checks).

상태는 여기서 정하고 화면은 그리기만 한다. 설치 전체를 보며 기억 내용은 읽지도 싣지도 않는다.
문제의 원인이 하나면 문제도 하나다: 작업자나 AI 탓에 멈춘 일에는 cause를 달아, 화면이 원인만 문제로 세게 한다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, get_args

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from folio_memory_server.config import Settings
from folio_memory_server.db.models import Job, WorkerSignal
from folio_memory_server.providers.http import Reason
from folio_memory_server.shared.app import App

SILENT_AFTER = timedelta(minutes=3)  # 신호는 30초마다 온다 (worker/presence.py). 몇 번 빠지는 것은 봐준다
LATE_AFTER = timedelta(minutes=15)
FLOW = ("extract", "dream", "review")  # 대화가 기억이 되는 차례. 모두 AI가 있어야 돈다
RESCHEDULED = frozenset({"switch_index"})  # 할 일이 남아 있는 한 작업자가 다시 건다. 다시 걸리지 않으면 할 일도 없어진 것이다
AI_REASONS = get_args(Reason)


@dataclass(frozen=True)
class _Queue:
    waiting: int = 0  # 때가 됐거나, 실패해서 쉬고 있는 작업
    due_since: datetime | None = None
    running: int = 0


@dataclass(frozen=True)
class _Ends:
    done_at: datetime | None = None
    failed_at: datetime | None = None
    failure: str = "other"

    @property
    def broken(self) -> bool:
        return self.failed_at is not None and (self.done_at is None or self.failed_at > self.done_at)


def _queues(s: Session, lease: timedelta) -> dict[str, _Queue]:
    before = aliased(Job)
    queued = Job.status == "queued"
    failed_keys = select(before.dedupe_key).where(before.status == "failed", before.dedupe_key.is_not(None))
    resting = or_(Job.attempts > 0, Job.dedupe_key.in_(failed_keys))
    rows = s.execute(
        select(
            Job.kind,
            func.count().filter(queued, or_(Job.run_after <= func.now(), resting)),
            func.min(Job.run_after).filter(queued),
            func.count().filter(Job.status == "running", Job.locked_at > func.now() - lease),
        )
        .where(Job.status.in_(("queued", "running")))
        .group_by(Job.kind)
    )
    return {kind: _Queue(waiting, due, running) for kind, waiting, due, running in rows}


def _ends(s: Session) -> dict[str, _Ends]:
    """일마다 마지막 성공과 마지막 실패. 겹친 작업에 자리를 내준 done(last_error 있음)은 끝낸 것이 아니다."""
    done = dict(
        s.execute(
            select(Job.kind, func.max(Job.finished_at)).where(Job.status == "done", Job.last_error.is_(None)).group_by(Job.kind)
        ).all()
    )
    failed = s.execute(
        select(Job.kind, Job.finished_at, func.coalesce(Job.failure, "other"))
        .ext(distinct_on(Job.kind))
        .where(Job.status == "failed")
        .order_by(Job.kind, Job.finished_at.desc())
    )
    ends = {kind: _Ends(done.get(kind), at, failure) for kind, at, failure in failed}
    return {kind: _Ends(at) for kind, at in done.items()} | ends


def _ai(s: Session, app: App, ends: dict[str, _Ends]) -> dict[str, Any]:
    """AI 연결. 마지막으로 끝난 일이 AI의 거절로 실패했으면 거절당하고 있는 것이다. 그 뒤에 된 일이 있으면 AI는 답하고 있다."""
    out: dict[str, Any] = {"state": "ok", "llm": app.can_think, "embed": app.can_embed, "reason": None, "since": None}
    if not (app.can_think and app.can_embed):
        return {**out, "state": "missing"}
    flow = [ends[k] for k in FLOW if k in ends]
    done = [x.done_at for x in flow if x.done_at]
    failed = [(x.failed_at, x.failure) for x in flow if x.failed_at]
    if not failed:
        return out
    failed_at, failure = max(failed)
    if failure not in AI_REASONS or (done and max(done) > failed_at):
        return out
    since = select(func.min(Job.finished_at)).where(Job.status == "failed", Job.kind.in_(FLOW), Job.failure.in_(AI_REASONS))
    if done:
        since = since.where(Job.finished_at > max(done))
    return {**out, "state": "refused", "reason": failure, "since": s.scalar(since)}


def _when(kind: str, cfg: Settings) -> dict[str, int] | None:
    """언제 도나. 화면이 숫자를 박아 두지 않게 설정값을 준다. 시킬 때만 도는 일은 None."""
    if kind == "extract":
        return {"turns": cfg.extract_every_turns, "quiet_seconds": cfg.extract_quiet_seconds}
    if kind == "dream":
        return {"after_seconds": cfg.notes_to_dream_seconds}
    if kind == "review":
        return {"daily_runs": cfg.review_daily_runs}
    return None


def _state(kind: str, q: _Queue, e: _Ends, now: datetime, worker_ok: bool, ai: str, off: bool) -> tuple[str, str | None]:
    """(상태, 원인). 위에서부터 처음 맞는 것 하나."""
    if off:
        return "off", None
    if not worker_ok:
        return "stopped", "worker"
    if ai == "missing" and kind in FLOW:
        return "waiting", "ai"
    if e.broken:
        return ("stopped", "ai") if ai == "refused" and e.failure in AI_REASONS else ("failed", None)
    if q.due_since and q.due_since < now - LATE_AFTER:
        return "late", None
    if q.running:
        return "running", None
    return ("ok" if e.done_at else "never"), None


def checks(app: App) -> dict[str, Any]:
    cfg: Settings = app.settings
    with app.db.tx() as s:
        now, seen_at, size = s.execute(
            select(func.now(), select(func.max(WorkerSignal.seen_at)).scalar_subquery(), func.pg_database_size(func.current_database()))
        ).one()
        queues, ends = _queues(s, timedelta(seconds=cfg.job_lease_seconds)), _ends(s)
        ai = _ai(s, app, ends)
    worker_ok = seen_at is not None and seen_at > now - SILENT_AFTER
    asked = [k for k, e in ends.items() if k not in FLOW and e.broken and (k not in RESCHEDULED or k in queues)]
    work = []
    for kind in (*FLOW, *sorted(asked)):
        q, e = queues.get(kind, _Queue()), ends.get(kind, _Ends())
        state, cause = _state(kind, q, e, now, worker_ok, ai["state"], off=kind == "review" and cfg.review_daily_runs == 0)
        work.append(
            {
                "kind": kind,
                "state": state,
                "cause": cause,
                "reason": e.failure if e.broken else None,
                "last_done_at": e.done_at,
                "failed_at": e.failed_at if e.broken else None,
                "waiting": q.waiting,
                "when": _when(kind, cfg),
            }
        )
    return {
        "checked_at": now,
        "worker": {"state": "ok" if worker_ok else "stopped", "seen_at": seen_at},
        "database": {"size_bytes": size},
        "ai": ai,
        "work": work,
    }
