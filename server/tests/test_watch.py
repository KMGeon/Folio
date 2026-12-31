"""The once-a-minute look at every job: missed, failed, stuck, lost, and one mail per change.

Time is walked a minute at a time, as the real loop does, with a heartbeat every
five minutes from each machine that is online.
"""

from datetime import UTC, datetime, timedelta

import pytest
from tests import job_fakes
from tests.conftest import CATALOG, EXAMPLE_JOBS
from tests.job_fakes import FakeMailer

from folio_server.jobs import watch
from folio_server.jobs.catalog import load_catalog
from folio_server.jobs.table import previous_slot
from folio_server.jobs.watch import HOST_SILENCE, STUCK_MARGIN, evaluate, health_of, span
from folio_server.shared.errors import StoreUnavailable

UTC = UTC
BACKUP = CATALOG.jobs_by_key["folio-backup"]  # on server1: 03:15, 09:15, 15:15, 21:15 in Korea
OFFSITE = CATALOG.jobs_by_key["offsite-backup"]  # hourly on mac1
CLEANUP = CATALOG.jobs_by_key["daily-cleanup"]  # inside folio-api: 04:30 in Korea
MIN = timedelta(minutes=1)
HOUR = timedelta(hours=1)
# 21:15 in Korea on 2026-11-19 is 12:15 UTC. Its deadline (15 minutes of grace) is 12:30.
SLOT = datetime(2026, 11, 19, 12, 15, tzinfo=UTC)
DEADLINE = SLOT + BACKUP.grace
START = SLOT - timedelta(minutes=30)  # 11:45, when folio begins to watch in these tests


class World:
    """folio looking once a minute, and machines that send a heartbeat every five."""

    def __init__(self, app, start=START):
        self.app, self.store, self.now = app, app.state.job_store, start
        self.online: set[str] = set()
        self.busy: dict[str, list[str]] = {}
        self.folio_up = True

    async def until(self, end: datetime) -> None:
        """Every minute up to and including `end`."""
        while self.now <= end:
            if self.folio_up:  # a heartbeat reaches folio only while folio is up
                if self.now.minute % 5 == 0:
                    for host in sorted(self.online):
                        await self.store.heartbeat(host, self.now, 2, "abc", self.busy.get(host, []))
                await evaluate(self.app, self.now)
            self.now += MIN

    async def ran(self, job, started, status="ok", **fields):
        row = await self.store.open_run(job, started, "server1")
        if status != "running":
            await self.store.finish_run(job.key, row["id"], status, started + timedelta(seconds=20), **fields)
        return row


@pytest.fixture
async def app(app, sql):
    job_fakes.install(app, sql)
    app.state.mailer = FakeMailer()
    return app


@pytest.fixture
def store(app):
    return app.state.job_store


@pytest.fixture
def mail(app):
    return app.state.mailer


@pytest.fixture
def world(app):
    w = World(app)
    w.online.add("server1")
    return w


def state(store, key="folio-backup"):
    return store.job_states[key]["state"]


def missed_slots(store, key="folio-backup"):
    return [r["scheduled_for"] for r in store.runs if r["job"] == key and r["status"] == "missed"]


def about(mail, word):
    return [subject for subject in mail.subjects() if word in subject]


# ---------- a job that runs ----------


async def test_a_job_that_ran_in_its_slot_stays_ok_and_nobody_is_mailed(app, world, store, mail):
    await world.until(SLOT)
    await world.ran(BACKUP, SLOT + timedelta(seconds=3), summary="12MB")
    await world.until(SLOT + HOUR)
    assert state(store) == "ok" and missed_slots(store) == [] and mail.sent == []
    assert app.state.judged_at == SLOT + HOUR


# ---------- missed ----------


async def test_a_slot_nobody_showed_up_for_is_missed_once_and_mailed_once(world, store, mail):
    await world.until(DEADLINE - MIN)
    assert state(store) == "ok" and missed_slots(store) == []  # still within the grace

    await world.until(DEADLINE)
    assert state(store) == "missed" and missed_slots(store) == [SLOT.isoformat()]
    assert mail.subjects() == ["[folio] DB 백업 놓침"]
    assert "11-19 21:15에 돌아야 했는데" in mail.sent[0][1]
    assert "https://folio.test/jobs" in mail.sent[0][1]

    await world.until(DEADLINE + 2 * HOUR)  # nothing new: no second row, no second mail
    assert missed_slots(store) == [SLOT.isoformat()] and len(mail.sent) == 1


async def test_a_later_good_run_brings_the_job_back_and_says_so(world, store, mail):
    await world.until(DEADLINE + 19 * MIN)
    assert state(store) == "missed"
    await world.ran(BACKUP, DEADLINE + 20 * MIN)  # by hand, outside the schedule
    await world.until(DEADLINE + 21 * MIN)
    assert state(store) == "ok"
    assert mail.subjects() == ["[folio] DB 백업 놓침", "[folio] DB 백업 복구"]
    assert "놓침 상태가 20분 동안 이어졌습니다" in mail.sent[1][1]
    assert missed_slots(store) == [SLOT.isoformat()]  # the record of the miss stays


async def test_a_failed_run_in_its_slot_is_failed_not_also_missed(world, store, mail):
    await world.until(SLOT)
    await world.ran(BACKUP, SLOT + timedelta(seconds=2), "failed", error="pg_dumpall: connection refused", exit_code=1)
    await world.until(DEADLINE + HOUR)
    assert state(store) == "failed" and missed_slots(store) == []
    assert mail.subjects() == ["[folio] DB 백업 실패"]
    assert "pg_dumpall: connection refused" in mail.sent[0][1]


async def test_slots_before_folio_began_to_watch_are_not_judged(app, store, mail):
    late = World(app, start=SLOT + 2 * HOUR)  # the first look comes two hours after the slot
    late.online.add("server1")
    await late.until(SLOT + 3 * HOUR)
    assert state(store) == "ok" and missed_slots(store) == [] and mail.sent == []


# ---------- a machine that connects for the first time ----------


async def test_a_machine_that_never_connected_is_promised_nothing(world, store, mail):
    world.online.clear()
    await world.until(START + 26 * HOUR)
    assert store.job_hosts["server1"]["state"] == "ok" and state(store) == "ok"
    assert missed_slots(store) == [] and missed_slots(store, OFFSITE.key) == []
    # The job inside folio was due in that time and is judged; the machines' jobs are not.
    assert mail.subjects() == ["[folio] 하루 정리 놓침"]


async def test_the_first_connection_does_not_make_every_earlier_slot_missed(world, store, mail):
    world.online.clear()
    await world.until(START + 26 * HOUR)  # deployed a day ago, the timers not installed yet
    world.online.update({"server1", "mac1"})  # installed now: first heartbeats at 13:50
    await world.until(START + 26 * HOUR + 40 * MIN)  # 14:25, before any promised slot is due
    assert missed_slots(store) == [] and missed_slots(store, OFFSITE.key) == []
    assert about(mail, "백업") == [] and about(mail, "연락") == []

    # From now on the slots are promised: the next hourly slot with no run is a miss.
    await world.until(START + 28 * HOUR + 30 * MIN)
    assert len(missed_slots(store, OFFSITE.key)) >= 1
    first_seen = datetime.fromisoformat(store.job_hosts["mac1"]["first_seen_at"])
    assert all(datetime.fromisoformat(slot) > first_seen for slot in missed_slots(store, OFFSITE.key))


async def test_a_slot_just_before_the_first_connection_was_never_promised(world, store):
    world.online.clear()
    await world.until(DEADLINE - 2 * MIN)  # 12:28, never connected; the 12:15 slot is in its grace
    world.online.add("server1")
    await world.until(DEADLINE + HOUR)  # first heartbeat at 12:30, on the deadline itself
    assert missed_slots(store) == []  # the machine was not there at 12:15


async def test_a_first_heartbeat_that_was_only_half_written_promises_nothing_yet(world, store, mail):
    world.online.clear()
    await world.until(DEADLINE - MIN)  # 12:29, never connected
    # The first heartbeat is two requests. "Last seen" was written, "first seen" was not.
    await store.heartbeat("server1", DEADLINE, 2, "abc", [])
    store._sql.execute("update app.job_hosts set first_seen_at = null where host = 'server1'")
    await world.until(DEADLINE + 4 * MIN)
    assert missed_slots(store) == []  # not judged as if the machine had been there all along

    world.online.add("server1")  # the next heartbeat, at 12:35, writes it
    await world.until(DEADLINE + HOUR)
    assert store.job_hosts["server1"]["first_seen_at"] == (DEADLINE + 5 * MIN).isoformat()
    assert missed_slots(store) == [] and about(mail, "백업") == []


# ---------- a machine that is silent ----------


async def test_a_silent_machine_is_lost_and_its_jobs_wait(world, store, mail):
    await world.until(SLOT - 5 * MIN)  # last heartbeat at 12:10
    world.online.clear()
    await world.until(DEADLINE + MIN)
    # Past the deadline, but the machine has not been heard from since: no verdict yet.
    assert state(store) == "ok" and missed_slots(store) == []
    assert store.job_hosts["server1"]["state"] == "lost"
    assert mail.subjects() == ["[folio] 서버 1 연락 끊김"]
    assert "11-19 21:10 이후로 연락이 없습니다" in mail.sent[0][1]

    await world.until(DEADLINE + 3 * HOUR)  # hours on: still one mail, still no verdict
    assert len(mail.sent) == 1 and missed_slots(store) == []


async def test_the_mails_say_times_on_the_servers_clock(app, world, store, mail):
    app.state.catalog = load_catalog(EXAMPLE_JOBS, "America/New_York")
    await world.until(DEADLINE)
    assert "11-19 07:15에 돌아야 했는데" in mail.sent[0][1]
    world.online.clear()
    await world.until(DEADLINE + HOUR)
    assert "11-19 07:30 이후로 연락이 없습니다" in mail.sent[1][1]


async def test_heard_within_the_grace_and_then_silent_is_not_yet_a_miss(world, store):
    await world.until(SLOT + 10 * MIN)  # last heartbeat at 12:25: after the slot, before the deadline
    world.online.clear()
    await world.until(DEADLINE + 5 * MIN)
    # It may have started at 12:26 and not told us yet: nothing is known.
    assert missed_slots(store) == [] and state(store) == "ok"


async def test_a_machine_that_comes_back_with_its_news_has_missed_nothing(world, store, mail):
    await world.until(SLOT - 5 * MIN)
    world.online.clear()
    await world.until(SLOT + HOUR)
    assert store.job_hosts["server1"]["state"] == "lost"

    # Back online: the wrapper first sends the run it could not report, then the heartbeat.
    await world.ran(BACKUP, SLOT + timedelta(seconds=2), summary="12MB")
    world.online.add("server1")
    await world.until(SLOT + 2 * HOUR)
    assert state(store) == "ok" and missed_slots(store) == []
    assert mail.subjects() == ["[folio] 서버 1 연락 끊김", "[folio] 서버 1 연락 복구"]


async def test_a_machine_that_comes_back_empty_handed_did_miss(world, store, mail):
    await world.until(SLOT - 5 * MIN)
    world.online.clear()
    await world.until(SLOT + HOUR)
    world.online.add("server1")  # back, with nothing to report
    await world.until(SLOT + 2 * HOUR)
    assert state(store) == "missed" and missed_slots(store) == [SLOT.isoformat()]
    assert mail.subjects() == ["[folio] 서버 1 연락 끊김", "[folio] 서버 1 연락 복구", "[folio] DB 백업 놓침"]


async def test_two_heartbeats_may_fail_before_a_machine_is_lost(world, store):
    await world.until(START)  # one heartbeat, at 11:45
    world.online.clear()
    await world.until(START + HOST_SILENCE)
    assert store.job_hosts["server1"]["state"] == "ok"
    await world.until(START + HOST_SILENCE + MIN)
    assert store.job_hosts["server1"]["state"] == "lost"


async def test_a_job_the_machine_says_is_still_running_waits_for_its_news(world, store, mail):
    """The start could not be reported, the heartbeats go on: not a miss while it runs."""
    await world.until(SLOT)
    world.busy["server1"] = ["folio-backup"]  # started at 12:15, the start report failed
    await world.until(DEADLINE + 20 * MIN)
    assert missed_slots(store) == [] and state(store) == "ok" and mail.sent == []

    # It ends and tells the whole run at once; the next heartbeat no longer lists it.
    await world.store.open_run(
        BACKUP,
        SLOT + timedelta(seconds=1),
        "server1",
        status="ok",
        finished_at=(DEADLINE + 21 * MIN).isoformat(),
        summary="12MB",
    )
    world.busy.clear()
    await world.until(DEADLINE + HOUR)
    assert missed_slots(store) == [] and state(store) == "ok" and mail.sent == []


async def test_a_job_that_stops_being_busy_without_any_news_did_miss(world, store, mail):
    await world.until(SLOT)
    world.busy["server1"] = ["folio-backup"]
    await world.until(DEADLINE + 10 * MIN)
    world.busy.clear()  # the wrapper died: nothing is running, nothing was told
    await world.until(DEADLINE + 20 * MIN)
    assert missed_slots(store) == [SLOT.isoformat()] and mail.subjects() == ["[folio] DB 백업 놓침"]


# ---------- folio itself was away ----------


async def test_silence_while_folio_was_down_is_not_held_against_a_machine(world, store, mail):
    await world.until(SLOT - 15 * MIN)  # 12:00, all well
    world.folio_up = False  # folio (or its database) is down: heartbeats cannot arrive
    await world.until(SLOT + 10 * MIN)
    world.folio_up = True  # back at 12:26, twenty-five minutes later
    await world.until(SLOT + 14 * MIN)
    assert store.job_hosts["server1"]["state"] == "ok" and about(mail, "연락") == []
    await world.until(SLOT + 2 * HOUR)  # the heartbeats resume: never lost
    assert about(mail, "연락") == []


async def test_a_restart_of_folio_does_not_call_a_lost_machine_back(app, world, store, mail):
    await world.until(SLOT - 5 * MIN)  # last heartbeat at 12:10
    world.online.clear()
    await world.until(SLOT + HOUR)
    assert store.job_hosts["server1"]["state"] == "lost"
    assert about(mail, "연락") == ["[folio] 서버 1 연락 끊김"]

    # folio is deployed: a new process that has not listened to anything yet.
    app.state.judged_at, app.state.listening_since, app.state.alerted = None, None, {}
    await world.until(SLOT + HOUR + MIN)
    assert store.job_hosts["server1"]["state"] == "lost"  # what was known stays
    await world.until(SLOT + 2 * HOUR)  # and listening long enough changes nothing
    assert store.job_hosts["server1"]["state"] == "lost"
    assert about(mail, "연락") == ["[folio] 서버 1 연락 끊김"]  # no "back", no second "lost"

    world.online.add("server1")  # really back
    await world.until(SLOT + 2 * HOUR + 10 * MIN)
    assert about(mail, "연락") == ["[folio] 서버 1 연락 끊김", "[folio] 서버 1 연락 복구"]


async def test_a_machine_still_silent_after_folio_is_back_is_lost_in_due_time(world, store, mail):
    await world.until(SLOT - 15 * MIN)
    world.folio_up = False
    world.online.clear()  # the machine went away during the outage
    await world.until(SLOT + 10 * MIN)
    world.folio_up = True
    back = world.now  # 12:26
    await world.until(back + HOST_SILENCE)
    assert store.job_hosts["server1"]["state"] == "ok"  # folio has listened for only twelve minutes
    await world.until(back + HOST_SILENCE + MIN)
    assert store.job_hosts["server1"]["state"] == "lost"
    assert about(mail, "연락") == ["[folio] 서버 1 연락 끊김"]


# ---------- failed and stuck ----------


async def test_a_job_that_failed_stays_failed_while_its_next_attempt_runs(world, store, mail):
    await world.until(SLOT)
    await world.ran(BACKUP, SLOT + timedelta(seconds=2), "failed", error="disk full", exit_code=1)
    await world.until(SLOT + 4 * MIN)
    assert state(store) == "failed"
    await world.ran(BACKUP, SLOT + 5 * MIN, "running")
    await world.until(SLOT + 8 * MIN)
    assert state(store) == "failed" and len(mail.sent) == 1


async def test_a_run_that_never_ends_is_stuck(world, store, mail):
    await world.until(SLOT)
    await world.ran(BACKUP, SLOT, "running")
    await world.until(SLOT + BACKUP.budget() + STUCK_MARGIN)
    assert state(store) == "ok"  # within what three attempts may take
    await world.until(SLOT + BACKUP.budget() + STUCK_MARGIN + MIN)
    assert state(store) == "stuck" and mail.subjects() == ["[folio] DB 백업 멈춤"]


async def test_late_news_of_a_failure_replaces_the_missed_mark(world, store, mail):
    await world.until(DEADLINE)
    assert missed_slots(store) == [SLOT.isoformat()]
    # The run had started a minute early by the machine's clock, and failed.
    await world.store.open_run(
        BACKUP,
        SLOT - MIN,
        "server1",
        status="failed",
        finished_at=(SLOT + MIN).isoformat(),
        error="disk full",
        exit_code=1,
    )
    await world.until(DEADLINE + 2 * MIN)
    assert missed_slots(store) == []  # one row for the slot, and it says failed
    assert [r["status"] for r in store.runs if r["job"] == BACKUP.key] == ["failed"]
    assert state(store) == "failed" and mail.subjects()[-1] == "[folio] DB 백업 실패"


def test_health_reads_the_newest_run_that_has_an_outcome():
    now = SLOT + HOUR

    def row(status, minutes_ago, **extra):
        started = now - minutes_ago * MIN
        return {"status": status, "started_at": started.isoformat(), "scheduled_for": started.isoformat(), **extra}

    assert health_of(BACKUP, [], now, "Asia/Seoul") == ("ok", None)
    assert health_of(BACKUP, [row("ok", 5), row("failed", 400)], now, "Asia/Seoul")[0] == "ok"
    assert health_of(BACKUP, [row("running", 5), row("missed", 400)], now, "Asia/Seoul")[0] == "missed"
    assert health_of(BACKUP, [row("failed", 5, exit_code=7)], now, "Asia/Seoul") == (
        "failed",
        "11-19 22:10에 시작한 실행이 실패했습니다.\n종료 코드 7",
    )
    # The same run on another server's clock.
    assert health_of(BACKUP, [row("failed", 5, exit_code=7)], now, "America/New_York")[1] == (
        "11-19 08:10에 시작한 실행이 실패했습니다.\n종료 코드 7"
    )


# ---------- mail ----------


async def test_a_mail_that_did_not_go_out_is_tried_again(world, store, mail):
    mail.failing = True
    await world.until(DEADLINE + 2 * MIN)
    assert state(store) == "missed" and mail.sent == []
    assert store.job_states["folio-backup"]["notified_state"] == "ok"  # still owed

    mail.failing = False
    await world.until(DEADLINE + 3 * MIN)
    assert mail.subjects() == ["[folio] DB 백업 놓침"]
    assert store.job_states["folio-backup"]["notified_state"] == "missed"


async def test_a_mail_that_went_out_is_not_sent_again_when_noting_it_failed(app, world, store, mail):
    await world.until(DEADLINE - MIN)
    noted = store.mark_notified

    async def unreachable(*args):
        raise StoreUnavailable("down")

    store.mark_notified = unreachable  # the mail goes out, writing that down does not
    await store.heartbeat("server1", DEADLINE, 2, "abc", [])
    with pytest.raises(StoreUnavailable):
        await evaluate(app, DEADLINE)
    with pytest.raises(StoreUnavailable):
        await evaluate(app, DEADLINE + MIN)
    assert mail.subjects() == ["[folio] DB 백업 놓침"]  # once, not once a minute

    store.mark_notified = noted
    await evaluate(app, DEADLINE + 2 * MIN)
    assert mail.subjects() == ["[folio] DB 백업 놓침"]
    assert store.job_states["folio-backup"]["notified_state"] == "missed"


async def test_a_time_the_database_writes_its_own_way_does_not_send_the_mail_again(app, world, store, mail):
    await world.until(DEADLINE - MIN)
    noted = store.mark_notified

    async def unreachable(*args):
        raise StoreUnavailable("down")

    store.mark_notified = unreachable  # the mail goes out, writing that down does not
    moment = DEADLINE + timedelta(microseconds=123450)
    await store.heartbeat("server1", moment, 2, "abc", [])
    with pytest.raises(StoreUnavailable):
        await evaluate(app, moment)
    row = store.job_states["folio-backup"]
    assert row["state_since"] == "2026-11-19T12:30:00.123450+00:00"
    row["state_since"] = "2026-11-19T12:30:00.12345+00:00"  # the same moment, as PostgreSQL returns it
    with pytest.raises(StoreUnavailable):
        await evaluate(app, moment + MIN)
    assert mail.subjects() == ["[folio] DB 백업 놓침"]

    store.mark_notified = noted
    await evaluate(app, moment + 2 * MIN)
    assert mail.subjects() == ["[folio] DB 백업 놓침"]


async def test_without_a_mail_account_the_state_is_kept_and_nothing_breaks(app, world, store):
    app.state.mailer = None
    await world.until(DEADLINE + MIN)
    assert state(store) == "missed"
    assert store.job_states["folio-backup"]["notified_state"] == "ok"


async def test_a_state_another_process_already_changed_is_not_mailed_twice(world, store, mail):
    await world.until(DEADLINE - MIN)

    async def lost_the_race(job, old, new, since, detail):
        return False  # the other copy of the server wrote it first, and mails it

    store.set_state = lost_the_race
    await world.until(DEADLINE + MIN)
    assert mail.sent == []


# ---------- jobs inside folio-api ----------


async def test_a_job_inside_folio_is_judged_without_waiting_for_any_machine(app, store, mail):
    slot = previous_slot(CLEANUP, SLOT)  # 04:30 in Korea, the same morning
    world = World(app, start=slot - 10 * MIN)
    await world.until(slot + CLEANUP.grace)
    assert state(store, "daily-cleanup") == "missed"
    assert mail.subjects() == ["[folio] 하루 정리 놓침"]


async def test_a_job_inside_folio_whose_start_was_not_recorded_waits_while_it_runs(app, store, mail):
    slot = previous_slot(CLEANUP, SLOT)
    world = World(app, start=slot - 10 * MIN)
    await world.until(slot)
    app.state.job_unreported.add("daily-cleanup")  # running since 04:30, the start not written
    await world.until(slot + CLEANUP.grace + 20 * MIN)
    assert missed_slots(store, "daily-cleanup") == [] and mail.sent == []

    # It ends and is recorded whole, on its slot.
    await store.open_run(
        CLEANUP,
        slot + timedelta(seconds=3),
        "api",
        status="ok",
        finished_at=(slot + CLEANUP.grace + 21 * MIN).isoformat(),
        summary="done",
    )
    app.state.job_unreported.clear()
    await world.until(slot + CLEANUP.grace + HOUR)
    assert state(store, "daily-cleanup") == "ok" and missed_slots(store, "daily-cleanup") == []
    assert mail.sent == []


async def test_a_job_inside_folio_that_ends_without_a_record_did_miss(app, store, mail):
    slot = previous_slot(CLEANUP, SLOT)
    world = World(app, start=slot - 10 * MIN)
    await world.until(slot)
    app.state.job_unreported.add("daily-cleanup")
    await world.until(slot + CLEANUP.grace + 5 * MIN)
    app.state.job_unreported.clear()  # over, and the end could not be written either
    await world.until(slot + CLEANUP.grace + 6 * MIN)
    assert missed_slots(store, "daily-cleanup") == [slot.isoformat()]
    assert mail.subjects() == ["[folio] 하루 정리 놓침"]


# ---------- housekeeping of the look itself ----------


async def test_a_quiet_minute_writes_nothing(app, world, store):
    await world.until(START)
    world.online.clear()  # no heartbeat in the next minutes either
    before = store.writes
    await world.until(START + 5 * MIN)
    assert store.writes == before  # no slot came due, no state changed


async def test_a_long_backlog_is_worked_off_a_bounded_piece_at_a_time(app, store, mail, monkeypatch):
    monkeypatch.setattr(watch, "MAX_SLOTS", 3)
    world = World(app)
    world.online.add("mac1")
    await world.until(START)  # connected and watched from 11:45
    # The looks stop for ten hours (the loop was stuck); heartbeats still arrive.
    moment = START + MIN
    while moment <= START + 10 * HOUR:
        if moment.minute % 5 == 0:
            await store.heartbeat("mac1", moment, 2, "abc", [])
        moment += MIN
    world.now = START + 10 * HOUR
    await world.until(world.now)
    assert len(missed_slots(store, OFFSITE.key)) == 3
    await world.until(world.now)
    assert len(missed_slots(store, OFFSITE.key)) == 6
    assert about(mail, "원격 백업") == ["[folio] 원격 백업 놓침"]


@pytest.mark.parametrize(
    "length,words",
    [
        (timedelta(seconds=20), "1분"),
        (timedelta(minutes=45), "45분"),
        (timedelta(hours=2), "2시간"),
        (timedelta(hours=2, minutes=10), "2시간 10분"),
        (timedelta(days=3, hours=4), "3일 4시간"),
        (timedelta(days=2), "2일"),
    ],
)
def test_a_length_of_time_in_words(length, words):
    assert span(length) == words
