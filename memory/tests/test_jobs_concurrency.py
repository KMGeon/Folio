"""작업 큐: 여러 작업자, 임대(lease), 조용한 종료."""

from __future__ import annotations

import dataclasses
import os
import signal
import threading
import time
import uuid
from datetime import UTC, datetime

import pytest

from folio_memory_server.worker import runner


@pytest.fixture
def short_lease(app):
    return dataclasses.replace(app, settings=app.settings.model_copy(update={"job_lease_seconds": 1}))


def _enqueue(app, n, kind="reindex"):
    with app.db.raw_tx() as c:
        for _ in range(n):
            c.execute("insert into memory_jobs (account, kind) values ('acct', %s)", (kind,))


def _jobs(app):
    with app.db.raw_tx() as c:
        return c.execute("select id, status, attempts, locked_by from memory_jobs order by id").fetchall()


def test_concurrent_claimers_never_share_a_job(app):
    n, workers = 60, 6
    _enqueue(app, n)
    got: dict[str, list[int]] = {}
    gate = threading.Barrier(workers)

    def work(name):
        gate.wait()
        mine = got.setdefault(name, [])
        while (job := runner.claim(app, name)) is not None:
            mine.append(job["id"])

    threads = [threading.Thread(target=work, args=(f"w{i}",)) for i in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    claimed = [j for ids in got.values() for j in ids]
    assert len(claimed) == n and len(set(claimed)) == n  # 빠짐도 겹침도 없다
    assert sum(1 for ids in got.values() if ids) > 1  # 실제로 나눠 가졌다
    assert all(j["status"] == "running" and j["attempts"] == 1 for j in _jobs(app))


def test_expired_lease_is_reclaimed_and_old_worker_cannot_finish(short_lease):
    app = short_lease
    _enqueue(app, 1)
    first = runner.claim(app, "dead")
    assert first is not None
    assert runner.claim(app, "other") is None  # 임대 중에는 아무도 못 가져간다
    with app.db.raw_tx() as c:
        c.execute("update memory_jobs set locked_at = now() - interval '5 seconds'")
    second = runner.claim(app, "other")
    assert second is not None and second["id"] == first["id"] and second["attempts"] == 2
    assert runner.finish(app, first, None) is False  # 늦게 돌아온 옛 작업자는 기록 못 한다
    assert runner.heartbeat(app, first) is False
    assert runner.finish(app, second, None) is True
    assert _jobs(app)[0]["status"] == "done"


def _results(app):
    with app.db.raw_tx() as c:
        return c.execute("select status, result from memory_jobs order by id").fetchall()


def test_only_the_worker_holding_the_lease_records_a_result(short_lease):
    app = short_lease
    _enqueue(app, 1)
    first = runner.claim(app, "dead")
    with app.db.raw_tx() as c:
        c.execute("update memory_jobs set locked_at = now() - interval '5 seconds'")
    second = runner.claim(app, "other")
    assert first is not None and second is not None
    assert runner.finish(app, first, None, result={"notes": 9, "skipped": 9}) is False
    assert _results(app) == [{"status": "running", "result": None}]  # 늦게 돌아온 옛 작업자의 결과는 남지 않는다
    assert runner.finish(app, second, None, result={"notes": 1, "skipped": 0}) is True
    assert _results(app) == [{"status": "done", "result": {"notes": 1, "skipped": 0}}]


def test_result_is_stored_as_plain_json_and_a_huge_one_is_only_marked(app):
    _enqueue(app, 4)
    small, huge, odd, empty = (runner.claim(app) for _ in range(4))
    run_id, started = uuid.UUID("11111111-2222-4333-8444-555555555555"), datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert runner.finish(app, small, None, result={"run_id": run_id, "started": started, "pages": [1, 2]})
    assert runner.finish(app, huge, None, result={"pages": list(range(3000))})  # JSON으로 약 17,000자: 한도 8,000자를 넘는다
    assert runner.finish(app, odd, None, result={("a", "b"): 1})  # JSON으로 못 바꾸는 결과여도 작업은 끝난다
    assert runner.finish(app, empty, None)  # 결과 없이 끝난 작업
    done = _results(app)
    assert [j["status"] for j in done] == ["done", "done", "done", "done"]
    assert [j["result"] for j in done] == [
        {"run_id": "11111111-2222-4333-8444-555555555555", "started": "2026-01-02 03:04:05+00:00", "pages": [1, 2]},
        {"truncated": True},
        {"unserializable": True},
        None,
    ]
    with app.db.raw_tx() as c:  # 결과가 없으면 JSON null이 아니라 빈 칸(NULL)이다
        assert c.execute("select count(*) as n from memory_jobs where result is null").fetchone()["n"] == 1


def test_heartbeat_keeps_long_job_leased(short_lease, monkeypatch):
    app = short_lease
    _enqueue(app, 1)
    stolen = []

    def slow(_app, job):
        time.sleep(2.5)  # 임대(1초)보다 길다
        stolen.append(runner.claim(app, "thief"))
        return {"ok": True}

    monkeypatch.setattr(runner, "run_job", slow)
    r = runner.tick(app, "busy")
    assert r is not None and r["result"] == {"ok": True}
    assert stolen == [None]  # 박동 덕분에 다른 작업자가 못 가져갔다
    assert _jobs(app)[0]["status"] == "done"


def test_job_that_keeps_killing_workers_fails(app):
    _enqueue(app, 1)
    with app.db.raw_tx() as c:
        c.execute("update memory_jobs set status='running', attempts=max_attempts, locked_at = now() - interval '1 day'")
    r = runner.tick(app)
    assert r is not None and "lease expired" in r["error"]
    assert _jobs(app)[0]["status"] == "failed"


def test_retry_does_not_collide_with_queued_duplicate(app, monkeypatch):
    with app.db.raw_tx() as c:
        c.execute("insert into memory_jobs (account, kind, payload, dedupe_key) values ('acct','reindex','{}','dup')")
    job = runner.claim(app)
    assert job is not None
    with app.db.raw_tx() as c:  # 실행 중에 같은 작업이 다시 예약됨
        c.execute("insert into memory_jobs (account, kind, payload, dedupe_key) values ('acct','reindex','{}','dup')")
    assert runner.finish(app, job, "boom") is True
    assert [j["status"] for j in _jobs(app)] == ["done", "queued"]


@pytest.fixture
def fast_loop(app):
    return dataclasses.replace(app, settings=app.settings.model_copy(update={"worker_idle_seconds": 0.05, "worker_schedule_seconds": 1e9}))


def _run_loop(app, stop, **kw):
    t = threading.Thread(target=runner.loop, args=(app,), kwargs={"stop": stop, **kw})
    t.start()
    return t


def test_loop_finishes_current_job_then_stops(fast_loop, monkeypatch):
    app = fast_loop
    _enqueue(app, 3)
    stop = threading.Event()
    ran = []

    def slow(_app, job):
        ran.append(job["id"])
        stop.set()  # 실행 중에 종료 신호
        time.sleep(0.3)
        return {}

    monkeypatch.setattr(runner, "run_job", slow)
    deadline_hit = []
    t = _run_loop(app, stop, on_deadline=lambda: deadline_hit.append(True))
    t.join(10)
    assert not t.is_alive()
    assert len(ran) == 1 and deadline_hit == []
    assert [j["status"] for j in _jobs(app)] == ["done", "queued", "queued"]  # 하던 것은 끝내고, 나머지는 손대지 않음


def test_stop_timeout_releases_job(fast_loop, monkeypatch):
    app = dataclasses.replace(fast_loop, settings=fast_loop.settings.model_copy(update={"worker_stop_timeout_seconds": 0.3}))
    _enqueue(app, 1)
    stop, started = threading.Event(), threading.Event()
    seen_at_deadline = []

    def stuck(_app, job):
        started.set()
        time.sleep(1.5)  # 종료 한도(0.3초)보다 오래 걸린다
        return {}

    monkeypatch.setattr(runner, "run_job", stuck)
    t = _run_loop(app, stop, on_deadline=lambda: seen_at_deadline.append(_jobs(app)[0]))
    assert started.wait(5)
    stop.set()
    t.join(10)
    assert not t.is_alive()
    # 한도에서 작업이 바로 대기로 돌아갔다 (시도 횟수 안 셈) → 다른 작업자가 곧바로 가져갈 수 있다
    assert seen_at_deadline and seen_at_deadline[0]["status"] == "queued" and seen_at_deadline[0]["attempts"] == 0
    # 늦게 끝난 옛 실행은 결과를 쓰지 못한다
    assert _jobs(app)[0]["status"] == "queued"


def test_worker_process_exits_on_sigterm(database_url, app):
    """실제 `folio-memory-server worker` 프로세스: SIGTERM을 받으면 작업을 마치고 0으로 끝난다."""
    import subprocess
    import sys

    _enqueue(app, 2)
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("MEMORY_")},
        "MEMORY_DATABASE_URL": database_url,
        "MEMORY_DEFAULT_ACCOUNT": "acct",
        "MEMORY_FAKE_MODELS": "1",
        "MEMORY_DB_SCHEMA": "memory",
        "MEMORY_WORKER_IDLE_SECONDS": "0.1",
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "folio_memory_server", "worker"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    try:
        for _ in range(200):
            if all(j["status"] == "done" for j in _jobs(app)):
                break
            time.sleep(0.05)
        assert all(j["status"] == "done" for j in _jobs(app))
        t0 = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0, out[-2000:]
    assert time.monotonic() - t0 < 5
    assert "stopped" in out


def test_sigterm_sets_stop():
    stop = threading.Event()
    old = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    try:
        runner.install_signal_handlers(stop)
        os.kill(os.getpid(), signal.SIGTERM)
        for _ in range(100):
            if stop.is_set():
                break
            time.sleep(0.01)
        assert stop.is_set()
    finally:
        signal.signal(signal.SIGTERM, old[0])
        signal.signal(signal.SIGINT, old[1])
