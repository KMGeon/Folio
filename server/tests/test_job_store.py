"""The scheduled-job tables (jobs/repo.py) against the real schema: one live run per slot,
late news replacing a missed mark, states that move only from what was read."""

from datetime import UTC, datetime, timedelta

import pytest
from tests.conftest import CATALOG

from folio_server.db.engine import Database
from folio_server.jobs.repo import JobStore
from folio_server.shared.errors import StoreUnavailable

UTC = UTC
BACKUP = CATALOG.jobs_by_key["mem0-backup"]  # 21:15 in Korea is 12:15 UTC
SLOT = datetime(2026, 11, 19, 12, 15, tzinfo=UTC)


@pytest.fixture
async def store(app):
    return app.state.job_store


def runs(sql):
    cur = sql.execute("select job, status, scheduled_for, started_at, host, summary from app.job_runs order by started_at, id")
    cols = [c.name for c in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


async def test_a_run_in_its_slot_is_written_on_that_slot(store, sql):
    row = await store.open_run(BACKUP, SLOT + timedelta(minutes=1), "oracle")
    assert row["status"] == "running" and row["scheduled_for"] == SLOT.isoformat()
    assert row["started_at"] == (SLOT + timedelta(minutes=1)).isoformat()
    assert runs(sql)[0]["scheduled_for"] == SLOT


async def test_late_news_replaces_the_missed_mark_and_nothing_is_inserted(store, sql):
    assert await store.insert_missed(BACKUP.key, SLOT)
    row = await store.open_run(
        BACKUP, SLOT + timedelta(minutes=3), "oracle", status="ok", finished_at=(SLOT + timedelta(minutes=4)).isoformat(), summary="late"
    )
    assert row["status"] == "ok" and row["summary"] == "late"
    (only,) = runs(sql)
    assert (only["status"], only["scheduled_for"], only["summary"]) == ("ok", SLOT, "late")


async def test_a_start_that_replaces_a_missed_mark_sets_it_running(store, sql):
    await store.insert_missed(BACKUP.key, SLOT)
    row = await store.open_run(BACKUP, SLOT + timedelta(minutes=2), "oracle")
    assert row["status"] == "running" and row["finished_at"] is None
    assert len(runs(sql)) == 1


async def test_a_second_run_in_a_taken_slot_is_kept_outside_the_schedule(store, sql):
    await store.open_run(BACKUP, SLOT, "oracle")
    second = await store.open_run(BACKUP, SLOT + timedelta(minutes=5), "oracle")
    assert second["scheduled_for"] is None
    assert [r["scheduled_for"] for r in runs(sql)] == [SLOT, None]


async def test_a_failed_run_leaves_its_slot_free_for_another_try(store, sql):
    first = await store.open_run(BACKUP, SLOT, "oracle")
    await store.finish_run(BACKUP.key, first["id"], "failed", SLOT + timedelta(minutes=1), error="boom")
    retry = await store.open_run(BACKUP, SLOT + timedelta(minutes=6), "oracle")
    assert retry["scheduled_for"] == SLOT.isoformat()


async def test_a_run_outside_the_schedule_has_no_slot(store, sql):
    row = await store.open_run(BACKUP, SLOT + timedelta(hours=2), "oracle")
    assert row["scheduled_for"] is None


async def test_finish_ends_only_a_running_run_of_that_job(store):
    row = await store.open_run(BACKUP, SLOT, "oracle")
    assert await store.finish_run("mem0-consolidate", row["id"], "ok", SLOT) is None
    done = await store.finish_run(BACKUP.key, row["id"], "ok", SLOT + timedelta(minutes=2), summary="fine", exit_code=0)
    assert done is not None and (done["status"], done["summary"], done["exit_code"]) == ("ok", "fine", 0)
    assert await store.finish_run(BACKUP.key, row["id"], "failed", SLOT + timedelta(minutes=3)) is None


async def test_recent_runs_newest_first_and_from_a_moment(store):
    for hours in (0, 6, 12):
        await store.open_run(BACKUP, SLOT + timedelta(hours=hours), "oracle")
    got = await store.recent_runs([BACKUP.key, "mem0-consolidate"], 2)
    assert [r["started_at"] for r in got[BACKUP.key]] == [(SLOT + timedelta(hours=h)).isoformat() for h in (12, 6)]
    assert got["mem0-consolidate"] == []
    since = await store.recent_runs([BACKUP.key], since=SLOT + timedelta(hours=6))
    assert len(since[BACKUP.key]) == 2


async def test_last_runs_before(store):
    await store.open_run(BACKUP, SLOT, "oracle")
    await store.open_run(BACKUP, SLOT + timedelta(hours=6), "oracle")
    got = await store.last_runs_before([BACKUP.key, "mem0-consolidate"], SLOT + timedelta(hours=1))
    assert got[BACKUP.key]["started_at"] == SLOT.isoformat() and got["mem0-consolidate"] is None


async def test_slot_has_run_counts_any_row_of_the_slot_failed_ones_too(store):
    assert not await store.slot_has_run(BACKUP.key, SLOT)
    row = await store.open_run(BACKUP, SLOT, "oracle")
    await store.finish_run(BACKUP.key, row["id"], "failed", SLOT)
    assert await store.slot_has_run(BACKUP.key, SLOT)


async def test_insert_missed_writes_the_slot_once(store, sql):
    assert await store.insert_missed(BACKUP.key, SLOT)
    assert not await store.insert_missed(BACKUP.key, SLOT)
    assert [r["status"] for r in runs(sql)] == ["missed"]


async def test_delete_runs_before(store, sql):
    await store.open_run(BACKUP, SLOT, "oracle")
    await store.open_run(BACKUP, SLOT + timedelta(days=2), "oracle")
    await store.delete_runs_before(SLOT + timedelta(days=1))
    assert len(runs(sql)) == 1


async def test_states_are_made_once_and_never_reset(store):
    await store.ensure_states([BACKUP.key], SLOT)
    assert await store.set_state(BACKUP.key, "ok", "failed", SLOT, "x")
    await store.ensure_states([BACKUP.key, "daily-cleanup"], SLOT + timedelta(hours=1))
    states = await store.states()
    assert states[BACKUP.key]["state"] == "failed" and states["daily-cleanup"]["state"] == "ok"
    assert states["daily-cleanup"]["judged_until"] == (SLOT + timedelta(hours=1)).isoformat()


async def test_a_state_moves_only_from_the_state_it_was_read_in(store):
    await store.ensure_states([BACKUP.key], SLOT)
    assert await store.set_state(BACKUP.key, "ok", "missed", SLOT, "a")
    assert not await store.set_state(BACKUP.key, "ok", "failed", SLOT, "b")
    assert (await store.states())[BACKUP.key]["detail"] == "a"


async def test_set_judged_and_mark_notified(store):
    await store.ensure_states([BACKUP.key], SLOT)
    await store.set_judged(BACKUP.key, SLOT + timedelta(minutes=30))
    await store.set_state(BACKUP.key, "ok", "failed", SLOT, None)
    assert await store.mark_notified("job_states", "job", BACKUP.key, "ok", "failed")
    assert not await store.mark_notified("job_states", "job", BACKUP.key, "ok", "failed")
    row = (await store.states())[BACKUP.key]
    assert row["judged_until"] == (SLOT + timedelta(minutes=30)).isoformat() and row["notified_state"] == "failed"


async def test_a_heartbeat_updates_the_machine_and_notes_the_first_contact_once(store):
    await store.heartbeat("oracle", SLOT, 2, "abc", ["mem0-backup"])
    await store.heartbeat("oracle", SLOT + timedelta(minutes=5), 3, "def", [])
    row = (await store.hosts())["oracle"]
    assert row["first_seen_at"] == SLOT.isoformat()
    assert row["last_seen_at"] == (SLOT + timedelta(minutes=5)).isoformat()
    assert (row["version"], row["manifest"], row["busy"]) == (3, "def", [])


async def test_hosts_are_made_once_and_their_state_moves_like_a_jobs(store):
    await store.ensure_hosts(["oracle", "macmini"], SLOT)
    assert await store.set_host_state("oracle", "ok", "lost", SLOT, "silent")
    await store.ensure_hosts(["oracle"], SLOT + timedelta(hours=1))
    hosts = await store.hosts()
    assert hosts["oracle"]["state"] == "lost" and hosts["macmini"]["state"] == "ok"
    assert await store.mark_notified("job_hosts", "host", "oracle", "ok", "lost")


async def test_forget_drops_what_is_no_longer_in_the_job_table(store):
    await store.ensure_states([BACKUP.key, "gone-job"], SLOT)
    await store.ensure_hosts(["oracle", "gone-host"], SLOT)
    await store.forget([BACKUP.key], ["oracle"])
    assert list(await store.states()) == [BACKUP.key]
    assert list(await store.hosts()) == ["oracle"]


async def test_an_unreachable_database_is_said_as_such():
    db = Database("postgresql://nobody:x@127.0.0.1:9/none", pool_size=1, max_overflow=0)  # allow-secret
    try:
        with pytest.raises(StoreUnavailable):
            await JobStore(db).states()
    finally:
        await db.close()
