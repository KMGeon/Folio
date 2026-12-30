"""The job table and the time math around it."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from tests.conftest import CATALOG

from folio_server.jobs import units as job_units
from folio_server.jobs.catalog import internal_jobs
from folio_server.jobs.table import (
    API,
    EARLY,
    Job,
    describe,
    latest_slots,
    next_slot,
    previous_slot,
    slot_for,
    slots_between,
    week_pattern,
)

UTC = UTC
BACKUP = CATALOG.jobs_by_key["folio-backup"]  # 03:15, 09:15, 15:15, 21:15 in Korea
# A weekly job for the time math; the example file has none.
DREAM = Job(key="weekly", name="주간", cron="0 4 * * 1", tz="Asia/Seoul", host=API)  # Monday 04:00 in Korea
OFFSITE = CATALOG.jobs_by_key["offsite-backup"]  # every hour at :30


SEOUL, NEW_YORK = "Asia/Seoul", "America/New_York"


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


WINTER, SUMMER = at("2026-01-15 00:00"), at("2026-07-15 00:00")


# ---------- slots ----------


@pytest.mark.parametrize(
    "now,previous,upcoming",
    [
        # 21:15 in Korea is 12:15 UTC.
        ("2026-11-19 12:50:00", "2026-11-19 12:15", "2026-11-19 18:15"),
        ("2026-11-19 12:15:00", "2026-11-19 12:15", "2026-11-19 18:15"),  # exactly on the slot
        ("2026-11-19 12:15:30", "2026-11-19 12:15", "2026-11-19 18:15"),
        ("2026-11-19 12:14:59", "2026-11-19 06:15", "2026-11-19 12:15"),
        ("2026-11-19 00:00:00", "2026-11-18 18:15", "2026-11-19 00:15"),
    ],
)
def test_the_slots_around_a_moment(now, previous, upcoming):
    assert previous_slot(BACKUP, at(now)) == at(previous)
    assert next_slot(BACKUP, at(now)) == at(upcoming)


def test_a_weekly_slot_is_read_in_the_zone_it_is_written_in():
    # Monday 2026-11-16 04:00 in Korea is Sunday 19:00 UTC.
    assert previous_slot(DREAM, at("2026-11-19 10:00")) == at("2026-11-15 19:00")
    assert next_slot(DREAM, at("2026-11-19 10:00")) == at("2026-11-22 19:00")


def test_slots_between_leaves_out_the_start_and_keeps_the_end():
    slots = slots_between(OFFSITE, at("2026-11-19 10:30"), at("2026-11-19 13:30"))
    assert slots == [at("2026-11-19 11:30"), at("2026-11-19 12:30"), at("2026-11-19 13:30")]
    assert slots_between(OFFSITE, at("2026-11-19 10:30"), at("2026-11-19 11:29")) == []
    assert len(slots_between(OFFSITE, at("2026-11-01 00:00"), at("2026-11-19 00:00"), limit=5)) == 5


def test_latest_slots_are_the_newest_of_a_window_oldest_first():
    window = (at("2026-11-19 10:30"), at("2026-11-19 13:30"))
    assert latest_slots(OFFSITE, *window, 10) == slots_between(OFFSITE, *window)
    # More slots than asked for: the oldest ones are left out, not the newest.
    assert latest_slots(OFFSITE, *window, 2) == [at("2026-11-19 12:30"), at("2026-11-19 13:30")]
    assert latest_slots(OFFSITE, at("2026-11-19 10:30"), at("2026-11-19 11:29"), 10) == []
    # A week written in Korean time, read back from a moment that is not on a slot.
    week = latest_slots(DREAM, at("2026-11-01 00:00"), at("2026-11-19 10:00:30.5"), 10)
    assert week == [at("2026-11-01 19:00"), at("2026-11-08 19:00"), at("2026-11-15 19:00")]


def test_a_run_belongs_to_its_slot_until_the_grace_is_over():
    slot = at("2026-11-19 12:15")
    assert slot_for(BACKUP, slot) == slot
    assert slot_for(BACKUP, slot + timedelta(seconds=4)) == slot
    assert slot_for(BACKUP, slot + BACKUP.grace) == slot
    assert slot_for(BACKUP, slot + BACKUP.grace + timedelta(seconds=1)) is None  # too late
    assert slot_for(BACKUP, slot - EARLY) == slot  # a clock running a little fast
    assert slot_for(BACKUP, slot - EARLY - timedelta(seconds=1)) is None


# ---------- the schedule in words ----------


def test_every_job_reads_naturally():
    assert {job.key: describe(job, SEOUL, WINTER) for job in CATALOG.jobs} == {
        "folio-backup": "매일 03:15, 09:15, 15:15, 21:15",
        "disk-check": "매일 12:00, 18:00",
        "offsite-backup": "매시 30분",
        "daily-cleanup": "매일 04:30",
    }


@pytest.mark.parametrize(
    "cron,tz,words",
    [
        ("0 3,9 * * *", "Etc/UTC", "매일 12:00, 18:00"),  # written in UTC, read in Korean time
        ("*/5 * * * *", "Asia/Seoul", "5분마다"),
        ("0 */2 * * *", "Asia/Seoul", "2시간마다 (00:00부터)"),
        ("0 9 * * 1,3,5", "Asia/Seoul", "매주 월·수·금요일 09:00"),
        ("0 9 * * 1-5", "Asia/Seoul", "매주 월·화·수·목·금요일 09:00"),
        ("30 20 * * 0", "Etc/UTC", "매주 월요일 05:30"),  # Sunday evening UTC is Monday in Korea
    ],
)
def test_other_shapes_of_schedule(cron, tz, words):
    assert describe(replace(BACKUP, cron=cron, tz=tz), SEOUL, WINTER) == words


@pytest.mark.parametrize(
    "zone,moment,words",
    [
        (SEOUL, WINTER, "매주 월요일 04:00"),
        ("Etc/UTC", WINTER, "매주 일요일 19:00"),
        ("Asia/Kolkata", WINTER, "매주 월요일 00:30"),
        (NEW_YORK, WINTER, "매주 일요일 14:00"),
        (NEW_YORK, SUMMER, "매주 일요일 15:00"),  # summer time there, none in Korea
    ],
)
def test_the_schedule_is_said_on_the_clock_of_the_zone_asked_for(zone, moment, words):
    assert describe(DREAM, zone, moment) == words


@pytest.mark.parametrize(
    "zone,moment,slot",
    [
        (SEOUL, WINTER, "2026-01-15 19:30"),
        ("Etc/UTC", WINTER, "2026-01-15 04:30"),
        (NEW_YORK, WINTER, "2026-01-15 09:30"),
        (NEW_YORK, SUMMER, "2026-07-15 08:30"),
    ],
)
def test_the_cleanup_fires_at_half_past_four_in_the_servers_zone(zone, moment, slot):
    (cleanup,) = internal_jobs(zone)
    assert next_slot(cleanup, moment) == at(slot)
    assert describe(cleanup, zone, moment) == "매일 04:30"


def test_week_pattern_lists_every_firing_time_once():
    assert week_pattern(DREAM, "Asia/Seoul") == [(0, 4, 0)]
    assert week_pattern(DREAM, "Etc/UTC") == [(6, 19, 0)]  # Sunday 19:00 UTC
    assert len(week_pattern(OFFSITE, "Asia/Seoul")) == 24 * 7


# ---------- the table itself ----------


def test_keys_are_unique_and_plain():
    keys = [job.key for job in CATALOG.jobs]
    assert len(set(keys)) == len(keys)
    assert all(key == key.lower() and 1 <= len(key) <= 40 for key in keys)
    assert len({host.key for host in CATALOG.hosts}) == len(CATALOG.hosts)


def test_every_job_names_a_place_to_run_and_how():
    for job in CATALOG.jobs:
        assert job.name.strip()
        if job.host == API:
            assert not job.command and job.log is None, job.key
        else:
            job_units.check(job, CATALOG.hosts_by_key[job.host])  # raises when the units could not say it


def test_no_job_can_run_into_its_own_next_slot():
    start = at("2026-11-02 00:00")
    for job in CATALOG.jobs:
        slots = slots_between(job, start, start + timedelta(days=28), 5000)
        shortest = min(b - a for a, b in zip(slots, slots[1:], strict=False))
        assert job.budget() < shortest, job.key
        assert job.grace < shortest, job.key
        assert job.retries >= 0 and job.timeout > timedelta(0)


def test_jobs_on_a_machine():
    assert [job.key for job in CATALOG.jobs_on("server1")] == ["folio-backup", "disk-check"]
    assert [job.key for job in CATALOG.jobs_on("mac1")] == ["offsite-backup"]
    assert [job.key for job in CATALOG.jobs_on(API)] == ["daily-cleanup"]
    assert describe(DREAM, SEOUL, WINTER) == "매주 월요일 04:00"
