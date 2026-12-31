"""점검(`GET /api/memory/checks`): Folio가 제 일을 하고 있는지. 상태는 여기서 정하고 화면은 그리기만 한다."""

from __future__ import annotations

import dataclasses

import pytest

from folio_memory_server.providers.missing import MissingEmbedder, MissingLLM
from folio_memory_server.shared import state

SECRET = "비밀 회의 내용"


def _worker(app, ago="0 seconds", worker_id="w1"):
    with app.db.raw_tx() as c:
        c.execute("insert into memory_workers (worker_id, seen_at) values (%s, now() - %s::interval)", (worker_id, ago))


def _job(app, kind, status, *, ago="0 seconds", failure=None, error=None, account="acct", key=None, attempts=1):
    """status가 queued면 ago만큼 전에 때가 된 작업, running이면 그때 박동한 작업, 나머지는 그때 끝난 작업."""
    error = error or (f"RuntimeError: {SECRET}" if status == "failed" else None)
    with app.db.raw_tx() as c:
        c.execute(
            """insert into memory_jobs (account, kind, status, dedupe_key, run_after, locked_at, finished_at, last_error, failure, attempts)
               values (%(a)s, %(k)s, %(s)s, %(d)s, now() - %(ago)s::interval,
                       case when %(s)s = 'running' then now() - %(ago)s::interval end,
                       case when %(s)s in ('done', 'failed') then now() - %(ago)s::interval end, %(e)s, %(f)s, %(n)s)""",
            {
                "a": account,
                "k": kind,
                "s": status,
                "d": key,
                "ago": ago,
                "e": error,
                "f": failure or ("other" if status == "failed" else None),
                "n": attempts,
            },
        )


@pytest.fixture
def checks(client, admin_h):
    def _checks():
        r = client.get("/api/memory/checks", headers=admin_h)
        assert r.status_code == 200, r.text
        body = r.json()
        return body, {w["kind"]: w for w in body["work"]}

    return _checks


def test_a_healthy_install_says_when_each_work_last_finished(app, checks):
    _worker(app)
    for kind in ("extract", "dream", "review"):
        _job(app, kind, "done", ago="12 minutes")
    body, work = checks()
    assert body["worker"]["state"] == "ok" and body["worker"]["seen_at"]
    assert body["ai"] == {"state": "ok", "llm": True, "embed": True, "reason": None, "since": None}
    assert body["database"]["size_bytes"] > 0 and body["checked_at"]
    assert list(work) == ["extract", "dream", "review"]  # 도는 차례 그대로
    assert all(w["state"] == "ok" and w["cause"] is None and w["last_done_at"] for w in work.values())


def test_times_and_counts_come_from_the_settings(app, checks):
    _worker(app)
    s = app.settings.model_copy(update={"extract_every_turns": 7, "extract_quiet_seconds": 120, "dream_notes_delay_seconds": 600})
    state.STATE["app"] = dataclasses.replace(app, settings=s)
    _, work = checks()
    assert work["extract"]["when"] == {"turns": 7, "quiet_seconds": 120}
    assert work["dream"]["when"] == {"after_seconds": 600}
    assert work["review"]["when"] == {"daily_runs": 20}


def test_a_worker_without_a_signal_stops_every_work_but_is_one_cause(app, checks):
    _worker(app, ago="4 minutes")
    _job(app, "extract", "queued", ago="1 minute")
    _job(app, "extract", "queued", ago="2 hours")
    _job(app, "dream", "failed", ago="1 minute")  # 작업자가 멈춘 것이 먼저다
    body, work = checks()
    assert body["worker"]["state"] == "stopped"
    assert {w["state"] for w in work.values()} == {"stopped"} and {w["cause"] for w in work.values()} == {"worker"}
    assert work["extract"]["waiting"] == 2


def test_a_worker_that_never_came_up_is_stopped(checks):
    body, _ = checks()
    assert body["worker"] == {"state": "stopped", "seen_at": None}


def test_the_newest_signal_counts_when_an_old_worker_was_replaced(app, checks):
    _worker(app, ago="2 hours", worker_id="old")
    _worker(app, ago="10 seconds", worker_id="new")
    assert checks()[0]["worker"]["state"] == "ok"


@pytest.mark.parametrize("missing", [{"llm": MissingLLM()}, {"embedder": MissingEmbedder()}])
def test_without_an_ai_key_work_waits_instead_of_failing(app, checks, missing):
    _worker(app)
    _job(app, "extract", "queued", ago="1 hour")
    state.STATE["app"] = dataclasses.replace(app, **missing)
    body, work = checks()
    assert body["ai"]["state"] == "missing"
    assert (body["ai"]["llm"], body["ai"]["embed"]) == ("llm" not in missing, "embedder" not in missing)
    assert {w["state"] for w in work.values()} == {"waiting"} and {w["cause"] for w in work.values()} == {"ai"}
    assert work["extract"]["waiting"] == 1


@pytest.mark.parametrize("why", ["no_credit", "key_refused", "rate_limited", "unreachable"])
def test_a_refusing_ai_is_the_cause_of_the_work_it_stopped(app, checks, why):
    _worker(app)
    _job(app, "dream", "done", ago="1 hour")
    _job(app, "extract", "failed", ago="8 minutes", failure=why, key="extract:1")
    _job(app, "extract", "failed", ago="2 minutes", failure=why, key="extract:2")
    _job(app, "extract", "queued", ago="-1 hour", key="extract:1", attempts=0)  # 거듭 실패해 쉬는 중
    _job(app, "extract", "queued", ago="-5 minutes", key="extract:3", attempts=0)  # 아직 때가 아닌 대화는 기다리는 것이 아니다
    body, work = checks()
    assert body["ai"]["state"] == "refused" and body["ai"]["reason"] == why
    since, last = body["ai"]["since"], work["extract"]["failed_at"]
    assert since < last  # 처음 거절당한 때부터
    assert (work["extract"]["state"], work["extract"]["cause"], work["extract"]["reason"]) == ("stopped", "ai", why)
    assert work["extract"]["waiting"] == 1
    assert work["dream"]["state"] == "ok"


def test_an_ai_that_answered_since_is_not_refusing(app, checks):
    """드림만 거절당했고 그 뒤 노트 뽑기는 됐다. AI는 답하고 있으니 문제는 드림에 남는다."""
    _worker(app)
    _job(app, "dream", "failed", ago="1 hour", failure="key_refused")
    _job(app, "extract", "done", ago="1 minute")
    body, work = checks()
    assert body["ai"]["state"] == "ok"
    assert (work["dream"]["state"], work["dream"]["cause"], work["dream"]["reason"]) == ("failed", None, "key_refused")


def test_the_latest_finish_decides_not_the_pile_of_old_failures(app, checks):
    _worker(app)
    _job(app, "extract", "failed", ago="2 days")
    _job(app, "extract", "done", ago="1 hour")
    _job(app, "dream", "done", ago="2 days")
    _job(app, "dream", "failed", ago="1 hour")
    _, work = checks()
    assert work["extract"]["state"] == "ok"
    assert (work["dream"]["state"], work["dream"]["cause"], work["dream"]["reason"]) == ("failed", None, "other")
    assert work["dream"]["failed_at"] > work["dream"]["last_done_at"]


def test_a_job_that_gave_way_to_its_duplicate_did_not_finish(app, checks):
    _worker(app)
    _job(app, "extract", "failed", ago="1 hour")
    _job(app, "extract", "done", ago="1 minute", error="superseded by queued duplicate: x")
    assert checks()[1]["extract"]["state"] == "failed"


def test_due_work_that_waits_too_long_is_late(app, checks):
    _worker(app)
    _job(app, "extract", "queued", ago="16 minutes")
    _job(app, "extract", "queued", ago="1 minute")
    _job(app, "dream", "queued", ago="14 minutes")
    _job(app, "dream", "done", ago="1 hour")
    _, work = checks()
    assert (work["extract"]["state"], work["extract"]["waiting"]) == ("late", 2)
    assert work["dream"]["state"] == "ok"


def test_running_and_never_ran(app, checks):
    _worker(app)
    _job(app, "extract", "running")
    _job(app, "dream", "running", ago="1 hour")  # 임대가 끝났다 = 그 작업자는 죽었다
    _, work = checks()
    assert [w["state"] for w in work.values()] == ["running", "never", "never"]


def test_review_turned_off_is_not_waiting(app, checks):
    _worker(app)
    state.STATE["app"] = dataclasses.replace(app, settings=app.settings.model_copy(update={"review_daily_runs": 0}))
    assert checks()[1]["review"]["state"] == "off"


def test_asked_for_work_shows_only_while_it_is_failed(app, checks):
    _worker(app)
    _job(app, "reindex", "done")
    _job(app, "switch_index", "failed", ago="1 hour", failure="rate_limited")
    _job(app, "switch_index", "queued", ago="-1 hour", attempts=0)
    body, work = checks()
    assert list(work) == ["extract", "dream", "review", "switch_index"]
    assert (work["switch_index"]["state"], work["switch_index"]["reason"], work["switch_index"]["when"]) == ("failed", "rate_limited", None)
    assert body["ai"]["state"] == "ok"  # 시킨 일 하나가 거절당한 것으로 노트 뽑기까지 멈췄다고 하지 않는다
    _job(app, "switch_index", "done")
    assert "switch_index" not in checks()[1]


def test_an_index_switch_nobody_needs_any_more_is_not_a_problem(app, checks):
    """바꾸다 실패했지만 옛 모델로 되돌렸다. 작업자가 다시 걸지 않으니 남은 일도 없다."""
    _worker(app)
    _job(app, "switch_index", "failed", ago="1 hour", failure="key_refused")
    assert list(checks()[1]) == ["extract", "dream", "review"]


def test_the_whole_install_is_counted_and_no_words_leave(app, checks, client, admin_h):
    _worker(app)
    _job(app, "extract", "failed", ago="1 minute", account="someone-else")
    _, work = checks()
    assert work["extract"]["state"] == "failed"
    raw = client.get("/api/memory/checks", headers=admin_h).text
    assert SECRET not in raw and "RuntimeError" not in raw and "someone-else" not in raw


def test_only_an_admin_may_look(client, make_key):
    assert client.get("/api/memory/checks", headers=make_key()).status_code == 403
    assert client.get("/api/memory/checks").status_code == 401
