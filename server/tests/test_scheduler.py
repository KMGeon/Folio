"""The clock inside folio-server: which copy acts, the daily cleanup, and the records of jobs run here."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from tests import job_fakes
from tests.conftest import CATALOG
from tests.job_fakes import FakeMailer

from folio_server.config import Settings
from folio_server.jobs import scheduler, slot
from folio_server.jobs import track as job_track
from folio_server.jobs.catalog import load_catalog
from folio_server.jobs.table import previous_slot
from folio_server.jobs.track import tracked
from folio_server.shared.errors import StoreUnavailable


def make_settings(tmp_path, **over) -> Settings:
    return Settings(server_database_url=SecretStr("postgresql://unused"), **over)


UTC = UTC
CLEANUP = CATALOG.jobs_by_key["daily-cleanup"]
# Monday 2026-11-16 04:00 in Korea is Sunday 19:00 UTC; the cleanup slot that day is 19:30 UTC.
MONDAY = datetime(2026, 11, 15, 19, 0, tzinfo=UTC)
CLEANUP_SLOT = datetime(2026, 11, 15, 19, 30, tzinfo=UTC)
MIN = timedelta(minutes=1)


@pytest.fixture
async def app(app, sql):
    job_fakes.install(app, sql)
    app.state.mailer = FakeMailer()
    return app


def rows(app, job):
    return [r for r in app.state.job_store.runs if r["job"] == job]


# ---------- which copy acts ----------


def write_map(tmp_path, live):
    path = tmp_path / "active.map"
    path.write_text(f"web blue\nserver {live}\n# folio-commit: abc\n# folio-switched: 1795079794\n")
    return str(path)


def test_only_the_copy_the_router_points_at_is_active(tmp_path):
    path = write_map(tmp_path, "green")
    assert slot.is_active(make_settings(tmp_path, folio_slot="green", folio_router_map=path)) is True
    assert slot.is_active(make_settings(tmp_path, folio_slot="blue", folio_router_map=path)) is False
    write_map(tmp_path, "blue")  # the deploy switched
    assert slot.is_active(make_settings(tmp_path, folio_slot="blue", folio_router_map=path)) is True


def test_a_single_copy_is_always_active(tmp_path):
    assert slot.is_active(make_settings(tmp_path)) is True  # no slot name: tests, a local run


def test_a_slot_that_cannot_read_the_map_does_nothing(tmp_path):
    blind = make_settings(tmp_path, folio_slot="blue", folio_router_map=str(tmp_path / "nowhere.map"))
    assert slot.is_active(blind) is False
    # No line for this service: this copy is not named.
    (tmp_path / "empty.map").write_text("active blue\nweb blue\n")
    assert slot.is_active(make_settings(tmp_path, folio_slot="blue", folio_router_map=str(tmp_path / "empty.map"))) is False


async def test_the_switched_out_copy_neither_runs_jobs_nor_judges_them(app, tmp_path):
    app.state.settings = app.state.settings.model_copy(update={"folio_slot": "blue", "folio_router_map": write_map(tmp_path, "green")})
    await scheduler.tick(app, CLEANUP_SLOT + MIN)
    assert app.state.job_store.writes == 0 and app.state.job_tasks == {} and app.state.judged_at is None


async def test_the_live_copy_starts_its_jobs_and_looks_at_all_of_them(app):
    await scheduler.tick(app, CLEANUP_SLOT + MIN)
    await asyncio.gather(*app.state.job_tasks.values())
    assert app.state.judged_at == CLEANUP_SLOT + MIN
    assert [r["status"] for r in rows(app, "daily-cleanup")] == ["ok"]


# ---------- the daily cleanup ----------


async def test_the_cleanup_runs_once_per_slot(app, monkeypatch):
    moment = [CLEANUP_SLOT + MIN]
    monkeypatch.setattr(job_track, "_now", lambda: moment[0])
    await scheduler._cleanup(app, moment[0])
    (row,) = rows(app, "daily-cleanup")
    assert row["status"] == "ok" and row["summary"] == "끝난 로그인 0개 정리"
    assert row["scheduled_for"] == CLEANUP_SLOT.isoformat() and row["host"] == "api"

    writes = app.state.job_store.writes
    for later in (2, 30, 600):  # the same slot, all day
        await scheduler._cleanup(app, CLEANUP_SLOT + later * MIN)
    assert app.state.job_store.writes == writes

    moment[0] = CLEANUP_SLOT + timedelta(days=1, minutes=1)
    await scheduler._cleanup(app, moment[0])
    assert len(rows(app, "daily-cleanup")) == 2


async def test_the_cleanup_waits_for_its_hour_in_the_servers_zone(app, monkeypatch):
    app.state.catalog = load_catalog("", "America/New_York")
    slot = datetime(2026, 11, 16, 9, 30, tzinfo=UTC)  # 04:30 in New York
    moment = [slot - timedelta(days=1) + MIN]
    monkeypatch.setattr(job_track, "_now", lambda: moment[0])
    await scheduler._cleanup(app, moment[0])
    moment[0] = CLEANUP_SLOT + MIN  # 04:30 in Korea comes in between and starts nothing
    await scheduler._cleanup(app, moment[0])
    assert len(rows(app, "daily-cleanup")) == 1
    moment[0] = slot + MIN
    await scheduler._cleanup(app, moment[0])
    assert [r["scheduled_for"] for r in rows(app, "daily-cleanup")] == [(slot - timedelta(days=1)).isoformat(), slot.isoformat()]


async def test_a_copy_that_just_started_does_not_repeat_a_cleanup_already_done(app, monkeypatch):
    monkeypatch.setattr(job_track, "_now", lambda: CLEANUP_SLOT + MIN)
    await scheduler._cleanup(app, CLEANUP_SLOT + MIN)
    app.state.cleanup_done = None  # as after a deploy: a new process with no memory
    await scheduler._cleanup(app, CLEANUP_SLOT + 5 * MIN)
    assert len(rows(app, "daily-cleanup")) == 1


async def test_a_cleanup_that_was_missed_is_still_done_late(app, monkeypatch):
    store = app.state.job_store
    await store.insert_missed("daily-cleanup", CLEANUP_SLOT)  # folio was down at 04:30
    late = CLEANUP_SLOT + timedelta(hours=3)
    monkeypatch.setattr(job_track, "_now", lambda: late)
    await scheduler._cleanup(app, late)
    assert [(r["status"], r["scheduled_for"]) for r in rows(app, "daily-cleanup")] == [
        ("missed", CLEANUP_SLOT.isoformat()),
        ("ok", None),  # outside the schedule, but done
    ]


async def test_the_cleanup_drops_old_records_and_what_left_the_job_table(app):
    store = app.state.job_store
    now = CLEANUP_SLOT + MIN
    backup = CATALOG.jobs_by_key["folio-backup"]
    await store.open_run(backup, now - timedelta(days=120), "server1")
    await store.open_run(backup, now - timedelta(days=5), "server1")
    await store.ensure_states(["folio-backup", "a-job-that-was-removed"], now)
    await store.ensure_hosts(["server1", "a-machine-that-was-removed"], now)

    assert await scheduler.daily_cleanup(app, now) == (True, "끝난 로그인 0개 정리")
    assert len(store.runs) == 1
    assert list(store.job_states) == ["folio-backup"] and list(store.job_hosts) == ["server1"]


# ---------- jobs side by side ----------


async def test_a_long_job_is_not_started_twice_and_does_not_hold_up_the_others(app, monkeypatch):
    gate = asyncio.Event()
    started = []

    async def slow(app, now):
        started.append(now)
        await gate.wait()

    monkeypatch.setitem(scheduler.INTERNAL, "slow-job", slow)
    await scheduler.tick(app, CLEANUP_SLOT + MIN)
    await scheduler.tick(app, CLEANUP_SLOT + 2 * MIN)  # the slow one is still going
    await asyncio.sleep(0)
    assert len(started) == 1
    await app.state.job_tasks["daily-cleanup"]
    assert [r["status"] for r in rows(app, "daily-cleanup")] == ["ok"]  # not held up
    gate.set()
    await app.state.job_tasks["slow-job"]


async def test_a_job_that_breaks_does_not_break_the_clock(app, monkeypatch):
    async def broken(app, now):
        raise RuntimeError("boom")

    monkeypatch.setitem(scheduler.INTERNAL, "broken-job", broken)
    await scheduler.tick(app, CLEANUP_SLOT + MIN)
    await asyncio.gather(*app.state.job_tasks.values())  # the failure stays inside its task
    assert app.state.judged_at == CLEANUP_SLOT + MIN


# ---------- records of the jobs that run here ----------


async def test_a_job_still_runs_when_its_record_cannot_be_written(app):
    app.state.job_store.down = True
    calls = []

    async def work():
        calls.append(1)
        return True, "done"

    await tracked(app, "daily-cleanup", work)
    assert calls == [1]


async def test_a_job_whose_start_could_not_be_recorded_is_recorded_whole_when_it_ends(app, monkeypatch):
    store = app.state.job_store
    began = CLEANUP_SLOT + timedelta(seconds=5)
    moment = [began]
    monkeypatch.setattr(job_track, "_now", lambda: moment[0])

    async def work():
        store.down = False  # the database is back while the job runs
        moment[0] = began + timedelta(seconds=40)
        return True, "끝난 로그인 0개 정리"

    store.down = True  # the start cannot be written
    await tracked(app, "daily-cleanup", work)
    (row,) = rows(app, "daily-cleanup")
    assert (row["status"], row["summary"]) == ("ok", "끝난 로그인 0개 정리")
    # With the time it really began, so it lands on its slot and the slot is not called missed.
    assert row["started_at"] == (CLEANUP_SLOT + timedelta(seconds=5)).isoformat()
    assert row["scheduled_for"] == CLEANUP_SLOT.isoformat()


async def test_a_run_whose_start_could_not_be_recorded_is_known_as_running_until_it_ends(app):
    store, seen = app.state.job_store, []

    async def work():
        seen.append(set(app.state.job_unreported))
        return True, "done"

    store.down = True  # neither the start nor the end can be written
    await tracked(app, "daily-cleanup", work)
    assert seen == [{"daily-cleanup"}] and app.state.job_unreported == set()

    store.down = False  # a start that was recorded needs no such note
    await tracked(app, "daily-cleanup", work)
    assert seen[-1] == set()

    async def breaks():
        seen.append(set(app.state.job_unreported))
        raise RuntimeError("boom")

    store.down = True
    with pytest.raises(RuntimeError):
        await tracked(app, "daily-cleanup", breaks)
    assert seen[-1] == {"daily-cleanup"} and app.state.job_unreported == set()


async def test_a_job_that_raises_is_recorded_as_failed_and_still_raises(app):
    async def work():
        raise StoreUnavailable("down")

    with pytest.raises(StoreUnavailable):
        await tracked(app, "daily-cleanup", work)
    (row,) = rows(app, "daily-cleanup")
    assert row["status"] == "failed" and row["error"].startswith("StoreUnavailable")


async def test_a_job_cut_off_by_a_restart_says_so(app):
    going = asyncio.Event()

    async def work():
        going.set()
        await asyncio.sleep(3600)

    task = asyncio.create_task(tracked(app, "daily-cleanup", work))
    await going.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    (row,) = rows(app, "daily-cleanup")
    assert (row["status"], row["error"]) == ("failed", "서버가 다시 시작되어 멈췄습니다")


async def test_the_record_names_the_copy_that_ran_the_job(app, tmp_path):
    assert job_track.host_name(app) == "api"
    app.state.settings = app.state.settings.model_copy(update={"folio_slot": "green", "folio_router_map": write_map(tmp_path, "green")})
    assert job_track.host_name(app) == "api-green"


def test_the_cleanup_slot_used_here_is_the_one_in_the_job_table():
    assert previous_slot(CLEANUP, CLEANUP_SLOT + MIN) == CLEANUP_SLOT


async def test_the_cleanup_also_ends_expired_sign_ins(app, make, sql):
    account = make.account("owner")
    await make.login(account)
    await make.login(account)
    sql.execute(
        "update app.login_sessions set expires_at = now() - interval '1 day' where token_hash = (select min(token_hash) from app.login_sessions)"
    )
    sql.execute(
        "insert into app.login_states (state_hash, verifier, nonce, next_path, expires_at) values ('s', 'v', 'n', '/', now() - interval '1 hour')"
    )
    ok, summary = await scheduler.daily_cleanup(app, datetime.now(UTC))
    assert ok and summary == "끝난 로그인 2개 정리"
    assert sql.execute("select count(*) from app.login_sessions").fetchone()[0] == 1
    assert sql.execute("select count(*) from app.login_states").fetchone()[0] == 0
