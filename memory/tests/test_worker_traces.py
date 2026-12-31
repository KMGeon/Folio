"""작업자가 남기는 두 흔적: 살아 있다는 신호(memory_workers)와 실패한 까닭의 종류(memory_jobs.failure). 점검(/checks)이 읽는다."""

from __future__ import annotations

import threading
import time

import psycopg
import pytest

from folio_memory_server.providers.http import ProviderError
from folio_memory_server.worker import presence, runner

SECRET = "비밀 회의 내용"


def _sign(app, worker_id, ago):
    with app.db.raw_tx() as c:
        c.execute("insert into memory_workers (worker_id, seen_at) values (%s, now() - %s::interval)", (worker_id, ago))


def _enqueue(app):
    with app.db.raw_tx() as c:
        c.execute("insert into memory_jobs (account, kind) values ('acct', 'extract')")


def _seen(app):
    with app.db.raw_tx() as c:
        return {
            r["worker_id"]: r["age"] for r in c.execute("select worker_id, extract(epoch from now() - seen_at) as age from memory_workers")
        }


def test_a_signal_is_one_line_per_worker_and_old_workers_are_forgotten(app):
    _sign(app, "gone", "25 hours")
    _sign(app, "yesterday", "23 hours")
    _sign(app, "me", "25 hours")
    presence.sign(app, "me")
    presence.sign(app, "me")
    seen = _seen(app)
    assert set(seen) == {"yesterday", "me"} and seen["me"] < 5


def test_the_signal_goes_on_while_a_long_job_runs(app, monkeypatch):
    busy, let_go = threading.Event(), threading.Event()

    def long_job(_app, _job):
        busy.set()
        assert let_go.wait(20)
        return {}

    monkeypatch.setattr(runner, "run_job", long_job)
    monkeypatch.setattr(presence, "EVERY_SECONDS", 0.05)
    _enqueue(app)
    stop = threading.Event()
    t = threading.Thread(target=runner.loop, args=(app,), kwargs={"stop": stop})
    t.start()
    try:
        assert busy.wait(20)
        with app.db.raw_tx() as c:
            c.execute("update memory_workers set seen_at = now() - interval '1 hour'")
        deadline = time.monotonic() + 10
        while _seen(app)[runner.WORKER_ID] > 60 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert _seen(app)[runner.WORKER_ID] < 60
    finally:
        let_go.set()
        stop.set()
        t.join(20)
    assert not t.is_alive() and not [x for x in threading.enumerate() if x.name == "presence"]


def test_a_broken_database_does_not_end_the_signal(app, monkeypatch):
    calls: list[int] = []
    again = threading.Event()

    def flaky(_app, _worker_id):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("db down")
        again.set()

    monkeypatch.setattr(presence, "EVERY_SECONDS", 0.01)
    monkeypatch.setattr(presence, "sign", flaky)
    with presence.signalling(app, "w"):
        assert again.wait(10)


@pytest.mark.parametrize(
    ("error", "failure"),
    [
        (ProviderError("X", 401, SECRET), "key_refused"),
        (ProviderError("X", 429, SECRET), "rate_limited"),
        (ProviderError("X", None, "연결할 수 없습니다"), "unreachable"),
        (RuntimeError(SECRET), "other"),
    ],
)
def test_a_failed_job_keeps_the_kind_of_its_failure(app, monkeypatch, error, failure):
    def fail(_app, _job):
        raise error

    monkeypatch.setattr(runner, "run_job", fail)
    _enqueue(app)
    assert runner.tick(app)
    with app.db.raw_tx() as c:
        row = c.execute("select status, failure from memory_jobs").fetchone()
        assert row == {"status": "queued", "failure": failure}  # 다시 해 볼 작업에도 남는다
        c.execute("update memory_jobs set run_after = now(), attempts = 4")
    runner.tick(app)
    monkeypatch.setattr(runner, "run_job", lambda *_: {})
    with app.db.raw_tx() as c:
        assert c.execute("select status, failure from memory_jobs").fetchone() == {"status": "failed", "failure": failure}
        c.execute("update memory_jobs set status = 'queued', run_after = now(), attempts = 0")
    runner.tick(app)
    with app.db.raw_tx() as c:
        assert c.execute("select status, failure from memory_jobs").fetchone() == {"status": "done", "failure": None}


def test_the_failure_column_holds_kinds_never_words(app):
    with pytest.raises(psycopg.errors.CheckViolation), app.db.raw_tx() as c:
        c.execute("insert into memory_jobs (account, kind, failure) values ('acct', 'extract', %s)", (SECRET,))
