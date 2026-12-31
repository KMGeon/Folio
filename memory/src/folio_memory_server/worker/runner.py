"""작업자: memory_jobs를 SKIP LOCKED로 하나씩 가져가 실행. 실패하면 늦춰 다시.

- 여러 작업자가 떠도 같은 작업을 두 번 가져가지 않는다 (FOR UPDATE SKIP LOCKED).
- 가져간 작업은 임대(lease)다. 실행 중에는 심장박동이 locked_at을 늘리고, 작업자가 죽어 박동이 멈추면
  임대가 끝난 뒤 다른 작업자가 다시 가져간다. 늦게 돌아온 옛 작업자의 결과 기록은 locked_by가 달라 무시된다.
- 성공한 작업이 한 일(만든 노트·버린 노트 수 등)은 memory_jobs.result에 남고 통계(/stats)가 읽는다.
- 실패한 까닭의 종류는 memory_jobs.failure에, 살아 있다는 신호는 memory_workers에 남고 점검(/checks)이 읽는다.
- SIGTERM·SIGINT: 지금 작업은 끝내고 멈춘다.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import socket
import threading
import time
import traceback
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from types import FrameType
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from folio_memory_server.ai import reindex as ai_reindex
from folio_memory_server.ai import status as ai_status
from folio_memory_server.db.models import Job
from folio_memory_server.db.pool import affected
from folio_memory_server.extract import service as extract
from folio_memory_server.pages import dream, review
from folio_memory_server.privacy import service as redact
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.search import reindex
from folio_memory_server.shared.app import App
from folio_memory_server.worker.presence import signalling
from folio_memory_server.worklog import day as worklog_day
from folio_memory_server.worklog import service as worklog
from folio_memory_server.worklog import week as worklog_week

log = logging.getLogger("folio_memory.worker")
WORKER_ID = f"{socket.gethostname()}:{uuid.uuid4().hex[:6]}"
RESULT_MAX = 8000  # memory_jobs.result에 남기는 결과의 한도 (JSON 글자 수)
RESULT_TEXT = frozenset({"summary"})  # 결과 중 기억에서 나온 글 (드림 요약). memory_jobs에는 남기지 않는다


def _lease(app: App) -> timedelta:
    return timedelta(seconds=app.settings.job_lease_seconds)


def _waiting(app: App) -> list[str]:
    """AI가 설정되지 않아 아직 할 수 없는 작업. 실패시키지 않고 대기열에 그대로 둔다."""
    kinds = []
    if not (app.can_think and app.can_embed):
        kinds += ["extract", "dream", "review"]
    if not app.can_embed:
        kinds += ["reindex", "redact"]
    if not app.can_think:
        kinds += ["worklog"]  # 검색용 AI는 쓰지 않는다
    return kinds


def claim(app: App, worker_id: str = WORKER_ID) -> dict[str, Any] | None:
    """실행할 작업 하나를 잠그고 running으로. 대기 중이고 때가 된 작업, 또는 임대가 끝난(작업자가 죽은) 작업."""
    lease = _lease(app)
    nxt = (
        select(Job.id)
        .where(
            or_(
                and_(Job.status == "queued", Job.run_after <= func.now()),
                and_(Job.status == "running", Job.locked_at < func.now() - lease),
            ),
            Job.kind.not_in(_waiting(app)),
        )
        .order_by(Job.run_after, Job.id)
        .with_for_update(skip_locked=True)
        .limit(1)
        .scalar_subquery()
    )
    token = f"{worker_id}:{uuid.uuid4().hex[:8]}"  # 가져갈 때마다 새 표 → 옛 작업자의 늦은 기록을 가려낸다
    with app.db.tx() as s:
        row = (
            s.execute(
                update(Job)
                .where(Job.id == nxt)
                .values(status="running", locked_at=func.now(), locked_by=token, attempts=Job.attempts + 1)
                .returning(*Job.__table__.c)
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None


def heartbeat(app: App, job: dict[str, Any]) -> bool:
    """임대 늘리기. 이미 다른 작업자가 가져갔으면 False."""
    with app.db.tx() as s:
        n = affected(
            s.execute(
                update(Job)
                .where(Job.id == job["id"], Job.locked_by == job["locked_by"], Job.status == "running")
                .values(locked_at=func.now())
            )
        )
    return n == 1


@contextmanager
def _beating(app: App, job: dict[str, Any]) -> Iterator[None]:
    stop = threading.Event()
    every = max(app.settings.job_lease_seconds / 3, 0.05)

    def beat():
        while not stop.wait(every):
            try:
                if not heartbeat(app, job):
                    log.warning("job %s lease lost", job["id"])
                    return
            except Exception:
                log.exception("heartbeat failed for job %s", job["id"])

    t = threading.Thread(target=beat, name=f"lease-{job['id']}", daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join()


def run_job(app: App, job: dict[str, Any]) -> dict:
    p, acct = job["payload"], job["account"]
    if job["kind"] == "extract":
        return extract.run(app, acct, p["session_id"], job["id"])
    if job["kind"] == "dream":
        return dream.run(app, acct, p["profile"], job["id"])
    if job["kind"] == "review":
        return review.run(app, acct, p["profile"], job["id"])
    if job["kind"] == "reindex":
        return reindex.reindex(app, acct)
    if job["kind"] == ai_reindex.KIND:
        return ai_reindex.run(app, job["id"])
    if job["kind"] == "redact":
        return redact.redact_episode(app, acct, p["episode_id"], p.get("phrases", []), p.get("reason", ""))
    if job["kind"] == "purge":
        return redact.purge_profile(app, acct, p["profile"])
    if job["kind"] == "worklog":
        if "week" in p:
            return worklog_week.run(app, acct, p["profile"], date.fromisoformat(p["week"]), job["id"])
        return worklog_day.run(app, acct, p["profile"], date.fromisoformat(p["day"]), job["id"])
    raise ValueError(f"unknown job kind {job['kind']}")


def _stored(result: Any) -> Any:
    """작업이 돌려준 값을 memory_jobs.result에 남길 모양으로 바꾼다.

    JSON이 못 담는 값(UUID·시각)은 글자로 바꾸고, 한도보다 크면 잘렸다는 표시만 남긴다.
    드림이 쓴 요약 글은 뺀다: 기억에서 나온 글은 memory_runs.summary 한 곳에만 있어야 가리기가 빠짐없이 고친다."""
    if isinstance(result, dict):
        result = {k: v for k, v in result.items() if k not in RESULT_TEXT}
    try:
        text = json.dumps(result, default=str, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):  # 글자가 아닌 키, NaN. 결과를 못 적는다고 이미 끝난 작업을 다시 돌리지는 않는다
        return {"unserializable": True}
    return json.loads(text) if len(text) <= RESULT_MAX else {"truncated": True}


def _failure(e: Exception) -> str:
    return (e.reason if isinstance(e, ProviderError) else None) or "other"


def finish(
    app: App, job: dict[str, Any], error: str | None, retry_in: float | None = None, result: Any = None, failure: str = "other"
) -> bool:
    """결과 기록. 임대를 잃었으면(다른 작업자가 가져감) 아무것도 바꾸지 않고 False.

    result: 성공한 작업이 돌려준 값. 통계(/stats)가 읽는다. 실패·재시도한 작업에는 남기지 않는다.
    failure: 실패한 까닭의 종류. 점검(/checks)이 읽는다."""
    q = update(Job).where(Job.id == job["id"], Job.status == "running", Job.locked_by == job.get("locked_by"))
    with app.db.tx() as s:
        if error is None:
            done: dict[str, Any] = {"status": "done", "finished_at": func.now(), "last_error": None, "failure": None}
            if result is not None:  # 없으면 칸을 비워 둔다 (None을 넣으면 JSON null이 들어간다)
                done["result"] = _stored(result)
            n = affected(s.execute(q.values(**done)))
        elif retry_in is not None or job["attempts"] < job["max_attempts"]:
            delay = retry_in if retry_in is not None else min(30 * 2 ** (job["attempts"] - 1), 3600)
            values = dict(
                status="queued",
                run_after=func.now() + timedelta(seconds=delay),
                last_error=error[:4000],
                failure=failure,
                attempts=Job.attempts - (1 if retry_in is not None else 0),  # Busy 재시도는 시도 횟수에 안 셈
            )
            try:
                with s.begin_nested():
                    n = affected(s.execute(q.values(**values)))
            except IntegrityError:
                # 그사이 같은 dedupe_key 작업이 새로 대기 중 → 그 작업이 같은 일을 하므로 이건 끝낸다
                n = affected(
                    s.execute(q.values(status="done", finished_at=func.now(), last_error=f"superseded by queued duplicate: {error[:3900]}"))
                )
        else:
            n = affected(s.execute(q.values(status="failed", finished_at=func.now(), last_error=error[:4000], failure=failure)))
    if n == 0:
        log.warning("job %s: lease lost, result not recorded", job["id"])
    return n == 1


class Current:
    """지금 실행 중인 작업 (종료 감시가 본다)."""

    def __init__(self) -> None:
        self.job: dict[str, Any] | None = None
        self.lock = threading.Lock()


def tick(app: App, worker_id: str = WORKER_ID, current: Current | None = None) -> dict | None:
    job = claim(app, worker_id)
    if not job:
        return None
    if current is not None:
        with current.lock:
            current.job = job
    try:
        return _execute(app, job)
    finally:
        if current is not None:
            with current.lock:
                current.job = None


def release(app: App, job: dict[str, Any]) -> bool:
    """종료 한도를 넘긴 작업을 바로 대기로 되돌린다 (시도 횟수 안 셈). 임대를 이미 잃었으면 False."""
    with app.db.tx() as s:
        n = affected(
            s.execute(
                update(Job)
                .where(Job.id == job["id"], Job.status == "running", Job.locked_by == job["locked_by"])
                .values(
                    status="queued",
                    run_after=func.now(),
                    locked_by=None,
                    attempts=Job.attempts - 1,
                    last_error="released on worker shutdown",
                )
            )
        )
    return n == 1


def _execute(app: App, job: dict[str, Any]) -> dict:
    if job["attempts"] > job["max_attempts"]:  # 임대가 거듭 끝남 = 작업이 작업자를 죽인다
        finish(app, job, "lease expired too many times (worker died while running)")
        return {"job": job["id"], "kind": job["kind"], "error": "lease expired too many times"}
    try:
        with _beating(app, job):
            result = run_job(app, job)
    except dream.Busy:
        finish(app, job, "dream busy", retry_in=60)
        return {"job": job["id"], "kind": job["kind"], "busy": True}
    except Exception as e:
        log.warning("job %s failed: %s", job["id"], e)
        finish(app, job, f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}", failure=_failure(e))
        ai_status.note(app, e)
        return {"job": job["id"], "kind": job["kind"], "error": str(e)}
    finish(app, job, None, result=result)
    return {"job": job["id"], "kind": job["kind"], "result": result}


def schedule(app: App) -> dict:
    return {
        "extract": extract.enqueue_due(app),
        "dream": dream.enqueue_due(app),
        "review": review.enqueue_due(app),
        "switch_index": ai_reindex.enqueue_due(app),
        "worklog": worklog.enqueue_due(app),
    }


def drain(app: App, max_jobs: int = 1000) -> list[dict]:
    """테스트·CLI용: 지금 실행 가능한 작업을 다 돌린다."""
    out = []
    for _ in range(max_jobs):
        r = tick(app)
        if r is None:
            break
        out.append(r)
    return out


def install_signal_handlers(stop: threading.Event) -> None:
    """SIGTERM·SIGINT → stop. 지금 작업은 끝까지 하고 loop가 멈춘다."""

    def handler(signum: int, _frame: FrameType | None):
        log.info("signal %s: finishing current job, then exiting", signum)
        stop.set()

    signal.signal(signal.SIGTERM, handler)
    signal.signal(signal.SIGINT, handler)


def _exit_now() -> None:
    os._exit(0)  # 작업은 이미 대기로 되돌렸다. 실행 중인 바깥 호출을 기다리지 않고 바로 끝낸다


def _shutdown_watch(app: App, stop: threading.Event, done: threading.Event, current: Current, on_deadline: Callable[[], object]) -> None:
    """종료 신호 뒤 worker_stop_timeout_seconds 안에 지금 작업이 안 끝나면 작업을 되돌리고 끝낸다."""
    stop.wait()
    if done.wait(app.settings.worker_stop_timeout_seconds):
        return
    with current.lock:
        job = current.job
    if job is not None:
        released = release(app, job)
        log.warning("job %s still running after %ss: released=%s, exiting", job["id"], app.settings.worker_stop_timeout_seconds, released)
    on_deadline()


def loop(
    app: App,
    stop: threading.Event | None = None,
    on_deadline: Callable[[], object] = _exit_now,
    current_app: Callable[[], App] | None = None,
) -> None:
    """작업자 본체. stop이 켜지면 지금 작업을 마치고 돌아온다. 한도를 넘기면 on_deadline (기본: 작업을 되돌리고 프로세스 끝).

    current_app: 작업마다 지금 모델 묶음을 준다 (Runtime.current). 없으면 app을 그대로 쓴다.
    """
    s = app.settings
    stop = stop or threading.Event()
    done, current = threading.Event(), Current()
    watch = threading.Thread(target=_shutdown_watch, args=(app, stop, done, current, on_deadline), name="shutdown-watch", daemon=True)
    watch.start()
    last = 0.0
    log.info("worker %s started (lease %ss, stop timeout %ss)", WORKER_ID, s.job_lease_seconds, s.worker_stop_timeout_seconds)
    try:
        with signalling(app, WORKER_ID):
            while not stop.is_set():
                try:
                    app = current_app() if current_app else app
                except Exception:  # DB 끊김: 갖고 있던 묶음으로 계속
                    log.exception("ai settings check failed")
                if time.monotonic() - last > s.worker_schedule_seconds:
                    try:
                        schedule(app)
                    except Exception:
                        log.exception("schedule failed")
                    last = time.monotonic()
                try:
                    r = tick(app, current=current)
                except Exception:  # DB 끊김 등: 잠깐 쉬고 다시
                    log.exception("tick failed")
                    r = None
                if r is None:
                    stop.wait(s.worker_idle_seconds)
    finally:
        done.set()
        stop.set()  # 감시 스레드도 끝낸다 (done이 먼저 켜져 있어 되돌리기는 안 한다)
    log.info("worker %s stopped", WORKER_ID)
