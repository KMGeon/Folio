"""What a scheduled job and a machine are, and the time math around them.

Which jobs and machines exist is the job catalog (catalog.py): the jobs inside folio-server
are code, the machines and their jobs come from the deployment's jobs file (FOLIO_JOBS_FILE).
From the catalog folio
- installs the timers on each machine (units.py, server/host/apply-jobs.sh): the
  machine's own scheduler (systemd, launchd) keeps time, nobody edits it by hand;
- runs the jobs that live inside folio-server (scheduler.py);
- knows when each job should have run, and says so when it did not (watch.py).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from cronsim import CronSim

API = "api"  # the "machine" of jobs that run inside folio-server
# A run that starts a little before its slot (clock drift) still belongs to that slot.
EARLY = timedelta(minutes=2)


@dataclass(frozen=True)
class Host:
    key: str
    name: str
    kind: str  # "systemd" or "launchd": which scheduler keeps time there
    tz: str  # the machine's own time zone (launchd fires in local time)
    ssh: str  # how server/host/apply-jobs.sh reaches it
    user: str
    wrapper: str  # where server/host/folio-job is installed
    url: str  # how the machine reaches folio


@dataclass(frozen=True)
class Job:
    key: str
    name: str
    cron: str  # five fields: minute hour day month weekday
    tz: str  # the zone `cron` is written in
    host: str  # API, or the key of a Host
    command: tuple[str, ...] = ()  # machine jobs only
    log: str | None = None  # machine jobs: the file their output is appended to
    grace: timedelta = timedelta(minutes=15)  # how late a run may start and still count
    timeout: timedelta = timedelta(hours=1)  # one attempt is stopped after this long
    retries: int = 0  # more attempts after a failed one, on the machine
    retry_delay: timedelta = timedelta(minutes=5)

    def budget(self) -> timedelta:
        """The longest a run can take with every retry used up."""
        return (self.retries + 1) * self.timeout + self.retries * self.retry_delay


# ---------- time math ----------


def previous_slot(job: Job, at: datetime) -> datetime:
    """The latest slot at or before `at`."""
    # cronsim walks back to slots strictly before the moment it is given.
    local = at.astimezone(ZoneInfo(job.tz)).replace(microsecond=0) + timedelta(seconds=1)
    return next(CronSim(job.cron, local, reverse=True)).astimezone(UTC)


def next_slot(job: Job, at: datetime) -> datetime:
    """The first slot after `at`."""
    return next(CronSim(job.cron, at.astimezone(ZoneInfo(job.tz)))).astimezone(UTC)


def slots_between(job: Job, after: datetime, until: datetime, limit: int = 500) -> list[datetime]:
    """Slots later than `after` and no later than `until`, oldest first."""
    out: list[datetime] = []
    for slot in CronSim(job.cron, after.astimezone(ZoneInfo(job.tz))):
        slot = slot.astimezone(UTC)
        if slot > until or len(out) >= limit:
            break
        out.append(slot)
    return out


def latest_slots(job: Job, after: datetime, until: datetime, limit: int) -> list[datetime]:
    """Slots later than `after` and no later than `until`, oldest first; the newest `limit` when there are more."""
    # cronsim walks back to slots strictly before the moment it is given.
    local = until.astimezone(ZoneInfo(job.tz)).replace(microsecond=0) + timedelta(seconds=1)
    out: list[datetime] = []
    for slot in CronSim(job.cron, local, reverse=True):
        slot = slot.astimezone(UTC)
        if slot <= after or len(out) >= limit:
            break
        out.append(slot)
    out.reverse()
    return out


def slot_for(job: Job, at: datetime) -> datetime | None:
    """The slot a run that starts at `at` belongs to; None when it is outside the schedule."""
    slot = previous_slot(job, at + EARLY)
    return slot if at <= slot + job.grace else None


def week_pattern(job: Job, zone: str) -> list[tuple[int, int, int]]:
    """Every (weekday, hour, minute) the job fires at in `zone` over one week; Monday is 0."""
    start = datetime(2026, 1, 5, tzinfo=ZoneInfo(zone))  # a Monday, midnight
    week = slots_between(job, start - timedelta(seconds=1), start + timedelta(days=7, seconds=-1), 20_000)
    local = [slot.astimezone(ZoneInfo(zone)) for slot in week]
    return sorted({(at.weekday(), at.hour, at.minute) for at in local})


_DAYS = "월화수목금토일"


def _clock(times: list[tuple[int, int]]) -> str:
    return ", ".join(f"{h:02d}:{m:02d}" for h, m in times)


def _daily(times: list[tuple[int, int]]) -> str:
    minutes = [h * 60 + m for h, m in times]
    gaps = {(b - a) % 1440 for a, b in zip(minutes, minutes[1:] + minutes[:1], strict=True)}
    if len(times) <= 6:
        return f"매일 {_clock(times)}"
    if len(gaps) == 1:
        step = gaps.pop()
        if step == 60:
            return f"매시 {times[0][1]}분"
        if step % 60 == 0:
            return f"{step // 60}시간마다 ({_clock(times[:1])}부터)"
        return f"{step}분마다"
    return f"하루 {len(times)}번"


def _minutes_ahead(zone: str, of: str, at: datetime) -> int:
    offset, other = (at.astimezone(ZoneInfo(name)).utcoffset() or timedelta(0) for name in (zone, of))
    return int((offset - other).total_seconds() // 60)


def describe(job: Job, zone: str, at: datetime) -> str:
    """The schedule in words, on the clock of `zone`: "매일 12:00, 18:00", "매주 월요일 04:00".

    `at` decides how far apart the two zones are: summer time moves one of them.
    """
    shift = _minutes_ahead(zone, job.tz, at)
    week = sorted((day * 1440 + hour * 60 + minute + shift) % (7 * 1440) for day, hour, minute in week_pattern(job, job.tz))
    by_day: dict[int, list[tuple[int, int]]] = {}
    for minutes in week:
        by_day.setdefault(minutes // 1440, []).append((minutes // 60 % 24, minutes % 60))
    if not by_day:
        return f"{job.cron} ({job.tz})"
    shapes = {tuple(times) for times in by_day.values()}
    if len(shapes) > 1:
        return f"{job.cron} ({job.tz})"  # a different timetable on different days: show it as written
    times = list(shapes.pop())
    if len(by_day) == 7:
        return _daily(times)
    days = "·".join(_DAYS[day] for day in sorted(by_day))
    return f"매주 {days}요일 {_clock(times)}" if len(times) <= 6 else f"매주 {days}요일 하루 {len(times)}번"
