"""Machines report their runs with a token; admins read how every job is doing."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from tests import job_fakes
from tests.conftest import CATALOG, EXAMPLE_JOBS
from tests.job_fakes import FakeMailer

from folio_server.jobs.catalog import load_catalog
from folio_server.jobs.router import AHEAD_MARKS, PAST_MARKS
from folio_server.jobs.router import public_lane as draw
from folio_server.jobs.table import EARLY, previous_slot
from folio_server.jobs.units import WRAPPER_VERSION, manifest

UTC = UTC
# Filled by the `api` fixture: the master's browser, and a job-report token of the master.
LOGIN: dict[str, str] = {}
TOKEN: dict[str, str] = {}
BACKUP = CATALOG.jobs_by_key["folio-backup"]
RUNS = "/api/jobs/folio-backup/runs"


@pytest.fixture
async def api(client, make, sql):
    alice = make.account("alice", "master")
    LOGIN.clear()
    LOGIN.update(await make.login(alice))
    TOKEN.clear()
    TOKEN.update({"X-API-Key": make.token(alice, agent="server1", scopes=("jobs:report",))})
    client.alice = alice
    job_fakes.install(client.app, sql)
    yield client
    LOGIN.clear()
    TOKEN.clear()


@pytest.fixture
def store(api):
    return api.app.state.job_store


async def as_member(api, make):
    return await make.login(make.account("bob", "member"))


def iso(moment: datetime) -> str:
    return moment.isoformat()


def last_slot() -> datetime:
    return previous_slot(BACKUP, datetime.now(UTC))


# ---------- reporting ----------


async def test_a_job_reports_its_start_and_its_end(api):
    r = await api.post(RUNS, json={"host": "server1", "version": 2}, headers=TOKEN)
    assert r.status_code == 201 and r.headers["cache-control"] == "no-store"
    started = r.json()
    assert started["status"] == "running" and started["host"] == "server1" and started["attempts"] == 1
    r = await api.patch(
        f"{RUNS}/{started['id']}",
        json={"status": "ok", "summary": "  backup ok 12MB  ", "exit_code": 0, "attempts": 2},
        headers=TOKEN,
    )
    assert r.status_code == 200
    body = r.json()
    assert (body["status"], body["summary"], body["attempts"]) == ("ok", "backup ok 12MB", 2)
    assert body["duration_seconds"] >= 0 and body["overdue"] is False
    again = await api.patch(f"{RUNS}/{started['id']}", json={"status": "failed"}, headers=TOKEN)
    assert again.status_code == 409  # a second end is refused


async def test_start_needs_no_body(api, store):
    assert (await api.post(RUNS, headers=TOKEN)).status_code == 201
    assert store.runs[0]["host"] is None


async def test_a_run_started_in_its_slot_is_recorded_on_that_slot(api):
    slot = last_slot()
    r = await api.post(RUNS, json={"started_at": iso(slot + timedelta(seconds=20))}, headers=TOKEN)
    assert datetime.fromisoformat(r.json()["scheduled_for"]) == slot
    # A second run in the same slot (someone ran it by hand) is kept, outside the schedule.
    r = await api.post(RUNS, json={"started_at": iso(slot + timedelta(seconds=40))}, headers=TOKEN)
    assert r.status_code == 201 and r.json()["scheduled_for"] is None


async def test_a_run_started_after_the_grace_is_outside_the_schedule(api):
    late = last_slot() + BACKUP.grace + timedelta(minutes=1)
    if late > datetime.now(UTC):  # the slot is too fresh for this case: use the one before
        late = previous_slot(BACKUP, last_slot() - timedelta(minutes=1)) + BACKUP.grace + timedelta(minutes=1)
    r = await api.post(RUNS, json={"started_at": iso(late)}, headers=TOKEN)
    assert r.status_code == 201 and r.json()["scheduled_for"] is None


async def test_late_news_of_a_run_replaces_the_missed_mark_of_its_slot(api, store):
    slot = previous_slot(BACKUP, last_slot() - timedelta(minutes=1))  # a slot well in the past
    assert await store.insert_missed(BACKUP.key, slot)
    r = await api.post(
        RUNS,
        json={
            "host": "server1",
            "status": "ok",
            "summary": "done",
            "exit_code": 0,
            "started_at": iso(slot + timedelta(seconds=5)),
            "finished_at": iso(slot + timedelta(seconds=25)),
        },
        headers=TOKEN,
    )
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "ok" and body["duration_seconds"] == 20
    assert datetime.fromisoformat(body["scheduled_for"]) == slot
    assert [run["status"] for run in store.runs] == ["ok"]  # the missed row became the run


async def test_a_whole_run_can_be_reported_at_once(api):
    started = datetime.now(UTC) - timedelta(hours=2)
    r = await api.post(
        RUNS,
        json={
            "status": "failed",
            "error": "boom",
            "exit_code": 3,
            "attempts": 3,
            "started_at": iso(started),
            "finished_at": iso(started + timedelta(minutes=4)),
        },
        headers=TOKEN,
    )
    body = r.json()
    assert r.status_code == 201
    assert (body["status"], body["error"], body["exit_code"], body["attempts"]) == ("failed", "boom", 3, 3)
    assert body["duration_seconds"] == 240


@pytest.mark.parametrize(
    "started",
    [
        lambda now: iso(now + timedelta(hours=1)),  # the future
        lambda now: iso(now - timedelta(days=8)),  # too old to be believed
        lambda now: now.replace(tzinfo=None).isoformat(),  # no zone
        lambda now: "yesterday",
    ],
)
async def test_times_a_machine_could_not_honestly_report_are_refused(api, store, started):
    r = await api.post(RUNS, json={"started_at": started(datetime.now(UTC))}, headers=TOKEN)
    assert r.status_code == 422 and store.runs == []


async def test_a_clock_a_few_minutes_fast_is_tolerated(api):
    r = await api.post(RUNS, json={"started_at": iso(datetime.now(UTC) + timedelta(minutes=2))}, headers=TOKEN)
    assert r.status_code == 201
    assert datetime.fromisoformat(r.json()["started_at"]) <= datetime.now(UTC)


async def test_unknown_jobs_and_runs_are_not_found(api):
    assert (await api.post("/api/jobs/rm-rf/runs", headers=TOKEN)).status_code == 404
    r = await api.patch(f"{RUNS}/nope", json={"status": "ok"}, headers=TOKEN)
    assert r.status_code == 404


async def test_a_job_that_lives_inside_folio_cannot_be_reported_from_outside(api, store):
    r = await api.post("/api/jobs/daily-cleanup/runs", headers=TOKEN)
    assert r.status_code == 409 and store.runs == []


async def test_a_run_of_another_job_cannot_be_ended(api):
    started = (await api.post(RUNS, headers=TOKEN)).json()
    r = await api.patch(f"/api/jobs/disk-check/runs/{started['id']}", json={"status": "ok"}, headers=TOKEN)
    assert r.status_code == 409


async def test_reported_text_is_masked_and_cut(api):
    started = (await api.post(RUNS, headers=TOKEN)).json()
    secret = "sk-ant-api03-" + "A1b2C3d4" * 8
    r = await api.patch(
        f"{RUNS}/{started['id']}",
        json={"status": "failed", "error": f"auth failed key={secret}\n" + "x" * 5000},
        headers=TOKEN,
    )
    error = r.json()["error"]
    assert secret not in error and len(error) == 2000 and error.endswith("…")


async def test_characters_the_database_cannot_keep_are_dropped_not_refused(api):
    """A NUL in a job's output must not make its report impossible to store, ever."""
    started = (await api.post(RUNS, headers=TOKEN)).json()
    r = await api.patch(
        f"{RUNS}/{started['id']}",
        json={"status": "failed", "summary": "done\u0000\u0007 12MB", "error": "line one\n\tline\u0000 two\u001b[0m"},
        headers=TOKEN,
    )
    assert r.status_code == 200
    assert r.json()["summary"] == "done 12MB"
    assert r.json()["error"] == "line one\n\tline two[0m"  # newline and tab stay
    only_noise = await api.post(RUNS, json={"status": "ok", "summary": "\u0000\u0000"}, headers=TOKEN)
    assert only_noise.status_code == 201 and only_noise.json()["summary"] is None


@pytest.mark.parametrize("who,scopes", [("master", ("memory",)), ("member", ("jobs:report",))])
async def test_only_an_admins_job_token_may_report(api, store, make, who, scopes):
    account = api.alice if who == "master" else make.account("bob", "member")
    token = {"X-API-Key": make.token(account, scopes=scopes)}
    assert (await api.post(RUNS, headers=token)).status_code == 403
    assert (await api.post("/api/job-hosts/server1/heartbeat", headers=token)).status_code == 403
    assert store.runs == [] and store.job_hosts == {}


async def test_a_job_token_cannot_touch_memories(api, make, sql):
    """It reports runs and nothing else, also when its scope is one this version does not know."""
    assert (await api.get("/memory/api/memory/brief", headers=TOKEN)).status_code == 403
    assert (await api.post("/mcp/connector", json={}, headers=TOKEN)).status_code == 403
    # A scope this version does not know grants nothing.
    odd = {"X-API-Key": make.token(api.alice, scopes=("sessions:write",))}
    assert (await api.get("/memory/api/memory/brief", headers=odd)).status_code == 403
    assert (await api.post(RUNS, headers=odd)).status_code == 403


# ---------- heartbeat ----------


async def test_a_machine_says_it_is_alive(api, store):
    r = await api.post(
        "/api/job-hosts/server1/heartbeat",
        json={"version": 2, "manifest": "0123456789abcdef", "busy": ["disk-check"]},
        headers=TOKEN,
    )
    assert r.status_code == 204 and r.content == b""
    row = store.job_hosts["server1"]
    assert (row["version"], row["manifest"], row["busy"]) == (2, "0123456789abcdef", ["disk-check"])
    first = row["first_seen_at"]
    assert datetime.now(UTC) - datetime.fromisoformat(row["last_seen_at"]) < timedelta(seconds=5)
    # The next one: nothing is running unreported any more, and the first contact stays as it was.
    assert (await api.post("/api/job-hosts/server1/heartbeat", headers=TOKEN)).status_code == 204
    assert store.job_hosts["server1"]["busy"] == [] and store.job_hosts["server1"]["first_seen_at"] == first


async def test_a_heartbeat_with_a_job_name_that_could_not_exist_is_refused(api, store):
    r = await api.post("/api/job-hosts/server1/heartbeat", json={"busy": ["../etc"]}, headers=TOKEN)
    assert r.status_code == 422 and store.job_hosts == {}


async def test_a_machine_that_is_not_in_the_job_table_is_not_found(api, store):
    assert (await api.post("/api/job-hosts/laptop/heartbeat", headers=TOKEN)).status_code == 404
    assert store.job_hosts == {}


# ---------- the screen ----------


async def test_overview_lists_every_job_and_machine(api, store):
    now = datetime.now(UTC)
    await store.ensure_states([job.key for job in CATALOG.jobs], now)
    await store.heartbeat("server1", now, WRAPPER_VERSION, manifest(CATALOG, CATALOG.hosts_by_key["server1"]), [])
    run = await store.open_run(BACKUP, now - timedelta(minutes=3), "server1")
    await store.finish_run(BACKUP.key, run["id"], "ok", now, summary="done")

    r = await api.get("/api/jobs", headers=LOGIN)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["judged_at"] is None and body["judging"] == "starting"  # this process has not looked yet
    assert body["alerts"] == {"enabled": False, "unsent": 0}

    hosts = {h["key"]: h for h in body["hosts"]}
    assert list(hosts) == ["server1", "mac1"]
    assert hosts["server1"]["name"] == "서버 1" and hosts["server1"]["state"] == "ok"
    assert hosts["server1"]["outdated"] is False and hosts["server1"]["drift"] is False
    assert hosts["mac1"]["last_seen_at"] is None  # never connected

    jobs = {j["key"]: j for j in body["jobs"]}
    assert list(jobs) == [job.key for job in CATALOG.jobs]
    backup = jobs["folio-backup"]
    assert backup["schedule"] == "매일 03:15, 09:15, 15:15, 21:15"
    assert (backup["host"], backup["host_name"], backup["state"]) == ("server1", "서버 1", "ok")
    assert backup["runs"][0]["summary"] == "done" and backup["last_ok_at"] and backup["running"] is False
    assert datetime.fromisoformat(backup["next_run_at"]) > now
    assert jobs["daily-cleanup"]["host_name"] == "folio 서버"


async def test_overview_says_schedules_in_the_servers_zone(api):
    api.app.state.catalog = load_catalog(EXAMPLE_JOBS, "Etc/UTC")
    jobs = {j["key"]: j for j in (await api.get("/api/jobs", headers=LOGIN)).json()["jobs"]}
    assert jobs["folio-backup"]["schedule"] == "매일 00:15, 06:15, 12:15, 18:15"
    assert jobs["daily-cleanup"]["schedule"] == "매일 04:30"
    cleanup = datetime.fromisoformat(jobs["daily-cleanup"]["next_run_at"]).astimezone(UTC)
    assert (cleanup.hour, cleanup.minute) == (4, 30)


async def test_overview_flags_what_needs_a_look(api, store):
    now = datetime.now(UTC)
    state = api.app.state
    state.mailer = FakeMailer()
    state.judged_at = now
    await store.ensure_states([job.key for job in CATALOG.jobs], now)
    await store.set_state("folio-backup", "ok", "failed", now, "disk full")
    await store.heartbeat("server1", now, WRAPPER_VERSION - 1, "feedfacefeedface", [])
    await store.open_run(BACKUP, now - timedelta(minutes=2), "server1")  # going right now
    stale = CATALOG.jobs_by_key["disk-check"]
    await store.open_run(stale, now - stale.budget() - timedelta(hours=1), "server1")  # never ended

    body = (await api.get("/api/jobs", headers=LOGIN)).json()
    assert body["judged_at"] == now.isoformat() and body["judging"] == "ok"
    assert body["alerts"] == {"enabled": True, "unsent": 1}  # the failure has not been mailed yet
    server1 = body["hosts"][0]
    assert server1["outdated"] is True and server1["drift"] is True
    jobs = {j["key"]: j for j in body["jobs"]}
    assert jobs["folio-backup"]["state"] == "failed" and jobs["folio-backup"]["detail"] == "disk full"
    assert jobs["folio-backup"]["running"] is True
    assert jobs["disk-check"]["running"] is False
    assert jobs["disk-check"]["runs"][0]["overdue"] is True


async def test_overview_is_for_admins(api, make):
    assert (await api.get("/api/jobs", headers=await as_member(api, make))).status_code == 403


async def test_everything_says_so_when_the_store_is_down(api, store):
    store.down = True
    for r in [
        await api.get("/api/jobs", headers=LOGIN),
        await api.post(RUNS, headers=TOKEN),
        await api.post("/api/job-hosts/server1/heartbeat", headers=TOKEN),
    ]:
        assert r.status_code == 503 and r.headers["retry-after"] == "30"


async def test_overview_says_when_nobody_is_looking_at_the_jobs(api):
    state = api.app.state
    state.started_at = datetime.now(UTC) - timedelta(minutes=30)  # up for a while, never looked
    assert (await api.get("/api/jobs", headers=LOGIN)).json()["judging"] == "stale"
    state.judged_at = datetime.now(UTC) - timedelta(minutes=10)  # looked once, then stopped
    assert (await api.get("/api/jobs", headers=LOGIN)).json()["judging"] == "stale"
    state.judged_at = datetime.now(UTC) - timedelta(minutes=1)
    assert (await api.get("/api/jobs", headers=LOGIN)).json()["judging"] == "ok"


# ---------- timeline ----------

TIMELINE = "/api/jobs/timeline"
HOUR = timedelta(hours=1)


def earlier_slot(slot: datetime) -> datetime:
    return previous_slot(BACKUP, slot - timedelta(seconds=1))


def lane(body: dict, key: str = "folio-backup") -> list[dict]:
    return next(job["marks"] for job in body["jobs"] if job["key"] == key)


def before(body: dict, key: str = "folio-backup") -> str | None:
    return next(job["before"] for job in body["jobs"] if job["key"] == key)


def statuses(body: dict, key: str = "folio-backup") -> list[str]:
    return [mark["status"] for mark in lane(body, key)]


async def test_timeline_says_how_every_slot_of_the_day_went(api, store):
    now = datetime.now(UTC)
    last = last_slot()  # the backup runs every six hours: four slots in a day, one in the next six hours
    missed, failed = earlier_slot(last), earlier_slot(earlier_slot(last))
    unwatched = earlier_slot(failed)
    await store.ensure_states([job.key for job in CATALOG.jobs], now)
    run = await store.open_run(BACKUP, last, "server1")
    await store.finish_run(BACKUP.key, run["id"], "ok", last + timedelta(seconds=19), summary="done")
    await store.insert_missed(BACKUP.key, missed)
    await store.open_run(BACKUP, failed, "server1", status="failed", finished_at=iso(failed + HOUR), error="disk full")

    r = await api.get(TIMELINE, headers=LOGIN)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["span"] == "day" and [job["key"] for job in body["jobs"]] == [job.key for job in CATALOG.jobs]
    start, at, end = (datetime.fromisoformat(body[k]) for k in ("from", "now", "until"))
    assert (at - start, end - at) == (timedelta(hours=24), timedelta(hours=6)) and at >= now

    assert [datetime.fromisoformat(m["at"]) for m in lane(body)] == [
        unwatched,
        failed,
        missed,
        last,
        last + 6 * HOUR,
    ]
    assert statuses(body) == ["none", "failed", "missed", "ok", "upcoming"]
    assert all(mark["scheduled"] for mark in lane(body))
    nobody, broke, _, went, coming = lane(body)
    assert nobody["run"] is None and coming["run"] is None
    assert broke["run"]["error"] == "disk full"
    assert went["run"]["summary"] == "done" and went["run"]["duration_seconds"] == 19


async def test_timeline_tells_a_slot_not_judged_yet_from_one_nobody_watched(api, store):
    now = datetime.now(UTC)
    last = last_slot()
    # No state yet: nobody is watching this job, so no empty slot is waiting for anything.
    assert statuses((await api.get(TIMELINE, headers=LOGIN)).json())[:4] == ["none"] * 4
    await store.ensure_states([BACKUP.key], now)
    # Judged up to just before the last slot (its machine has been silent, say): that slot waits.
    await store.set_judged(BACKUP.key, last - timedelta(seconds=1))
    assert statuses((await api.get(TIMELINE, headers=LOGIN)).json()) == [
        "none",
        "none",
        "none",
        "waiting",
        "upcoming",
    ]


async def test_timeline_shows_a_run_outside_the_schedule_where_it_started(api, store):
    started = earlier_slot(last_slot()) + HOUR  # an hour after a slot: long past its grace
    run = await store.open_run(BACKUP, started, "server1")
    await store.finish_run(BACKUP.key, run["id"], "ok", started + timedelta(seconds=5))
    outside = [mark for mark in lane((await api.get(TIMELINE, headers=LOGIN)).json()) if not mark["scheduled"]]
    assert [(datetime.fromisoformat(m["at"]), m["status"]) for m in outside] == [(started, "ok")]
    assert outside[0]["run"]["scheduled_for"] is None


async def test_timeline_shows_the_newest_run_of_a_slot_that_was_tried_twice(api, store):
    slot = earlier_slot(last_slot())
    await store.open_run(BACKUP, slot, "server1", status="failed", finished_at=iso(slot), error="first try")
    again = await store.open_run(BACKUP, slot + timedelta(minutes=5), "server1")
    await store.finish_run(BACKUP.key, again["id"], "ok", slot + timedelta(minutes=6))
    on_slot = [m for m in lane((await api.get(TIMELINE, headers=LOGIN)).json()) if m["at"] == slot.isoformat()]
    assert [(m["status"], m["run"]["id"]) for m in on_slot] == [("ok", again["id"])]


async def test_timeline_says_how_a_job_stood_before_the_part_it_draws(api, store):
    assert before((await api.get(TIMELINE, headers=LOGIN)).json()) is None  # it never ran
    long_ago = previous_slot(BACKUP, datetime.now(UTC) - timedelta(days=3))
    await store.open_run(BACKUP, earlier_slot(long_ago), "server1", status="ok", finished_at=iso(earlier_slot(long_ago)))
    await store.open_run(BACKUP, long_ago, "server1", status="failed", finished_at=iso(long_ago), error="x")
    day = (await api.get(TIMELINE, headers=LOGIN)).json()
    # The newest run from before the day decides; it is not one of the day's marks.
    assert before(day) == "failed" and all(mark["run"] is None for mark in lane(day))
    week = (await api.get(TIMELINE, params={"span": "week"}, headers=LOGIN)).json()
    assert before(week) is None and [m["status"] for m in lane(week) if m["run"]] == ["ok", "failed"]
    # A run that never reported its end has stood as stuck ever since.
    stale = CATALOG.jobs_by_key["disk-check"]
    await store.open_run(stale, datetime.now(UTC) - timedelta(days=2), "server1")
    assert before((await api.get(TIMELINE, headers=LOGIN)).json(), stale.key) == "stuck"


async def test_timeline_calls_a_run_that_never_ended_stuck(api, store):
    stale = CATALOG.jobs_by_key["disk-check"]
    await store.open_run(stale, datetime.now(UTC) - stale.budget() - HOUR, "server1")
    body = (await api.get(TIMELINE, headers=LOGIN)).json()
    stuck = [mark for mark in lane(body, stale.key) if mark["status"] == "stuck"]
    assert len(stuck) == 1 and stuck[0]["run"]["overdue"] is True


async def test_timeline_of_a_week_reaches_further_and_expects_nothing_of_a_job_that_is_off(api, store):
    asked = {}
    read, read_older = store.recent_runs, store.last_runs_before

    async def recent_runs(jobs, limit, since):
        asked["since"] = since
        return await read(jobs, limit, since=since)

    async def last_runs_before(jobs, before):
        asked["before"] = before
        return await read_older(jobs, before)

    store.recent_runs, store.last_runs_before = recent_runs, last_runs_before
    body = (await api.get(TIMELINE, params={"span": "week"}, headers=LOGIN)).json()
    start, at, end = (datetime.fromisoformat(body[k]) for k in ("from", "now", "until"))
    assert body["span"] == "week" and (at - start, end - at) == (timedelta(days=7), timedelta(days=1))
    # Only the runs of that week are read (a run may start a little before its slot), and
    # the one newest run from before them.
    assert asked == {"since": start - EARLY, "before": start - EARLY}
    # Every hour for eight days.
    assert len(lane(body, "offsite-backup")) == 8 * 24
    assert len(lane(body, "daily-cleanup")) == 8


def test_a_job_with_more_slots_than_can_be_drawn_shows_the_ones_nearest_to_now():
    now = datetime(2026, 11, 20, 0, 0, 30, tzinfo=UTC)
    start, end = now - timedelta(hours=24), now + timedelta(hours=6)
    minute = timedelta(minutes=1)
    busy = replace(BACKUP, cron="* * * * *")  # 1440 slots behind, 360 ahead

    def ran(at: datetime) -> dict:
        return {
            "id": iso(at),
            "job": busy.key,
            "status": "ok",
            "started_at": iso(at),
            "scheduled_for": iso(at),
            "finished_at": iso(at),
        }

    newest = now.replace(second=0)
    long_ago = start + HOUR
    drawn = draw(busy, [ran(newest - 10 * minute), ran(long_ago)], None, None, start, end, now)
    marks = drawn["marks"]
    behind = [m for m in marks if m["status"] != "upcoming"]
    ahead = [m for m in marks if m["status"] == "upcoming"]
    # Behind now: the newest slots, with the run that is among them. Ahead: the nearest ones.
    assert (len(behind), len(ahead)) == (PAST_MARKS, AHEAD_MARKS)
    assert datetime.fromisoformat(behind[0]["at"]) == newest - (PAST_MARKS - 1) * minute
    assert datetime.fromisoformat(behind[-1]["at"]) == newest
    assert [m["at"] for m in behind if m["run"]] == [iso(newest - 10 * minute)]
    assert datetime.fromisoformat(ahead[0]["at"]) == newest + minute
    assert datetime.fromisoformat(ahead[-1]["at"]) == newest + AHEAD_MARKS * minute
    # The run from before the drawn part is no mark, and nothing is claimed about that time.
    assert drawn["before"] is None
    assert draw(busy, [], ran(start - HOUR), None, start, end, now)["before"] is None
    # Exactly as many slots as fit is not "more than can be drawn": the window is drawn whole.
    snug = newest - PAST_MARKS * minute
    whole = draw(busy, [], ran(snug - HOUR), None, snug, end, now)
    assert len([m for m in whole["marks"] if m["status"] != "upcoming"]) == PAST_MARKS and whole["before"] == "ok"
    assert draw(busy, [], ran(snug - HOUR), None, snug - minute, end, now)["before"] is None


def test_the_newest_run_behind_the_drawn_part_says_how_the_job_stood():
    now = datetime(2026, 11, 20, 0, 0, 30, tzinfo=UTC)
    start, end = now - timedelta(hours=24), now + timedelta(hours=6)

    def outside(at: datetime, status: str) -> dict:  # a run outside the schedule
        return {"id": status, "job": BACKUP.key, "status": status, "started_at": iso(at), "finished_at": iso(at)}

    rows = [outside(start - timedelta(seconds=30), "failed"), outside(start - timedelta(seconds=90), "ok")]
    earlier = outside(start - timedelta(days=2), "ok")
    assert draw(BACKUP, rows, earlier, None, start, end, now)["before"] == "failed"
    # Exactly on the edge is behind it, not a mark.
    edge = draw(BACKUP, [outside(start, "ok")], None, None, start, end, now)
    assert edge["before"] == "ok" and all(mark["run"] is None for mark in edge["marks"])
    # Nothing behind it among these rows: the one from before them decides.
    assert draw(BACKUP, [], earlier, None, start, end, now)["before"] == "ok"
    assert draw(BACKUP, [], None, None, start, end, now)["before"] is None


async def test_timeline_is_for_admins_and_says_so_when_it_cannot_answer(api, store, make):
    assert (await api.get(TIMELINE, params={"span": "year"}, headers=LOGIN)).status_code == 422
    store.down = True
    assert (await api.get(TIMELINE, headers=LOGIN)).status_code == 503
    assert (await api.get(TIMELINE, headers=await as_member(api, make))).status_code == 403
