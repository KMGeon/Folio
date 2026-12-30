"""Scheduled jobs: machines report their runs with a token, admins read how every job is doing."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from folio_memory.redaction import redact
from folio_server.auth.deps import jobs_agent, require_admin
from folio_server.auth.principal import Principal
from folio_server.jobs.catalog import Catalog
from folio_server.jobs.schemas import JobRun, JobsOverview, JobTimeline
from folio_server.jobs.table import (
    API,
    EARLY,
    Job,
    describe,
    latest_slots,
    next_slot,
    slots_between,
)
from folio_server.jobs.units import WRAPPER_VERSION, manifest
from folio_server.jobs.watch import STUCK_MARGIN
from folio_server.shared.errors import StoreUnavailable

router = APIRouter()
_NO_STORE = {"Cache-Control": "no-store"}
SUMMARY_MAX = 500
ERROR_MAX = 2000
# A report that arrives late (the machine was cut off) may be this old, and no older.
LATE_LIMIT = timedelta(days=7)
CLOCK_SLACK = timedelta(minutes=5)
JUDGING_STALE = timedelta(minutes=5)  # the look happens every minute; this long without one is wrong
# What the timeline shows for each span a reader may ask for: how far back, and how far ahead.
SPANS = {
    "day": (timedelta(hours=24), timedelta(hours=6)),
    "week": (timedelta(days=7), timedelta(days=1)),
}
# Slots drawn per job, behind now and ahead of it. A job that fires more often than fits
# shows the ones nearest to now. (Every hour for a week is 168 behind and 24 ahead.)
PAST_MARKS = 200
AHEAD_MARKS = 40
WINDOW_RUNS = 1000  # rows read per job for the timeline

_HostName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]{1,64}$")]


class RunReport(BaseModel):
    """The start of a run. With `status`, a whole run that could not be reported while it ran."""

    host: _HostName | None = None
    version: int | None = Field(default=None, ge=0, le=100_000)
    started_at: AwareDatetime | None = None  # only when the news comes late
    status: Literal["ok", "failed"] | None = None
    finished_at: AwareDatetime | None = None
    # Longer text is cut, not refused: a job must never fail to report because it said too much.
    summary: str | None = None
    error: str | None = None
    exit_code: int | None = Field(default=None, ge=-1_000_000, le=1_000_000)
    attempts: int | None = Field(default=None, ge=1, le=20)


class FinishRun(BaseModel):
    status: Literal["ok", "failed"]
    finished_at: AwareDatetime | None = None
    summary: str | None = None
    error: str | None = None
    exit_code: int | None = Field(default=None, ge=-1_000_000, le=1_000_000)
    attempts: int | None = Field(default=None, ge=1, le=20)


class Heartbeat(BaseModel):
    version: int | None = Field(default=None, ge=0, le=100_000)
    manifest: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{1,64}$")] | None = None
    # Jobs running on the machine right now whose start could not be reported.
    busy: list[Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")]] = Field(default_factory=list, max_length=50)


def _unavailable() -> HTTPException:
    return HTTPException(503, "저장 서버에 연결할 수 없습니다")


def _catalog(request: Request) -> Catalog:
    return request.app.state.catalog


def _job(catalog: Catalog, key: str) -> Job:
    job = catalog.jobs_by_key.get(key)
    if job is None:
        raise HTTPException(404, "작업표에 없는 작업입니다")
    return job


# Control characters a job may print (a NUL above all: the database cannot store it, and a
# report that can never be stored would be sent again and again). Newline and tab stay.
_UNPRINTABLE = dict.fromkeys([*range(0x00, 0x09), 0x0B, 0x0C, *range(0x0E, 0x20), 0x7F])


def _clean(text: str | None, limit: int) -> str | None:
    """Job output goes through the memory SDK's secret masking (the one rule list), then is cut to size."""
    text = (text or "").translate(_UNPRINTABLE).strip()
    if not text:
        return None
    masked = redact(text)
    return masked if len(masked) <= limit else masked[: limit - 1] + "…"


def _when(given: datetime | None, now: datetime) -> datetime:
    """A time a machine reported, or now. Its clock may be a little off; a lot is refused."""
    if given is None:
        return now
    if given > now + CLOCK_SLACK or given < now - LATE_LIMIT:
        raise HTTPException(422, "시각이 너무 오래됐거나 미래입니다")
    return min(given, now)


def _result(body: RunReport | FinishRun) -> dict:
    fields = {
        "exit_code": body.exit_code,
        "summary": _clean(body.summary, SUMMARY_MAX),
        "error": _clean(body.error, ERROR_MAX),
    }
    if body.attempts is not None:
        fields["attempts"] = body.attempts
    return fields


def _judging(state, now: datetime) -> str:
    """Whether this copy of the server is looking at the jobs: ok, starting (just booted) or stale."""
    if state.judged_at is not None:
        return "ok" if now - state.judged_at <= JUDGING_STALE else "stale"
    return "starting" if now - state.started_at <= JUDGING_STALE else "stale"


def _duration(row: dict) -> float | None:
    if not row.get("finished_at"):
        return None
    started = datetime.fromisoformat(row["started_at"])
    return max(0.0, (datetime.fromisoformat(row["finished_at"]) - started).total_seconds())


def _overdue(job: Job, row: dict, now: datetime) -> bool:
    started = datetime.fromisoformat(row["started_at"])
    return row["status"] == "running" and now - started > job.budget() + STUCK_MARGIN


def public_run(job: Job, row: dict, now: datetime) -> dict:
    return {
        "id": row["id"],
        "job": row["job"],
        "status": row["status"],
        "overdue": _overdue(job, row, now),  # still "running" long past its limit
        "scheduled_for": row.get("scheduled_for"),
        "started_at": row["started_at"],
        "finished_at": row.get("finished_at"),
        "duration_seconds": _duration(row),
        "host": row.get("host"),
        "attempts": row.get("attempts") or 1,
        "exit_code": row.get("exit_code"),
        "summary": row.get("summary"),
        "error": row.get("error"),
    }


def public_job(catalog: Catalog, job: Job, state: dict | None, runs: list[dict], now: datetime) -> dict:
    last_ok = next((r for r in runs if r["status"] == "ok"), None)
    host = catalog.hosts_by_key.get(job.host)
    return {
        "key": job.key,
        "name": job.name,
        "host": job.host,
        "host_name": host.name if host else "folio 서버",
        "schedule": describe(job, catalog.timezone, now),
        "state": state["state"] if state else "ok",
        "state_since": state["state_since"] if state else None,
        "detail": state.get("detail") if state else None,
        "running": any(r["status"] == "running" and not _overdue(job, r, now) for r in runs),
        "next_run_at": next_slot(job, now).isoformat(),
        "last_ok_at": last_ok["finished_at"] if last_ok else None,
        "runs": [public_run(job, r, now) for r in runs],
    }


def public_host(catalog: Catalog, key: str, name: str, row: dict | None) -> dict:
    row = row or {}
    version = row.get("version")
    return {
        "key": key,
        "name": name,
        "state": row.get("state", "ok"),
        "state_since": row.get("state_since"),
        "last_seen_at": row.get("last_seen_at"),  # null: never connected
        "version": version,
        "outdated": version is not None and version < WRAPPER_VERSION,
        # What is installed on the machine is not what the job table says now.
        "drift": bool(row.get("manifest")) and row["manifest"] != manifest(catalog, catalog.hosts_by_key[key]),
    }


@router.get("/api/jobs", response_model=JobsOverview)
async def overview(request: Request, response: Response, _: Principal = Depends(require_admin)) -> dict:
    response.headers.update(_NO_STORE)
    state = request.app.state
    store = state.job_store
    catalog = _catalog(request)
    try:
        states = await store.states()
        hosts = await store.hosts()
        runs = await store.recent_runs([job.key for job in catalog.jobs])
    except StoreUnavailable:
        raise _unavailable() from None
    now = datetime.now(UTC)
    known = [states[j.key] for j in catalog.jobs if j.key in states] + [hosts[h.key] for h in catalog.hosts if h.key in hosts]
    return {
        "checked_at": now.isoformat(),
        # When this copy of the server last looked at every job; null right after it started.
        "judged_at": state.judged_at.isoformat() if state.judged_at else None,
        "judging": _judging(state, now),
        "alerts": {
            "enabled": state.mailer is not None,
            "unsent": sum(1 for row in known if row["state"] != row["notified_state"]),
        },
        "hosts": [public_host(catalog, h.key, h.name, hosts.get(h.key)) for h in catalog.hosts],
        "jobs": [public_job(catalog, job, states.get(job.key), runs[job.key], now) for job in catalog.jobs],
    }


def public_lane(
    job: Job,
    rows: list[dict],
    earlier: dict | None,
    judged_until: datetime | None,
    start: datetime,
    end: datetime,
    now: datetime,
) -> dict:
    """How every slot of `job` between `start` and `end` went, and its runs outside the schedule.

    `rows` are the runs of that time, newest first; `earlier` is the newest one from before
    them. `before` in the answer is how the job stood when the window begins; nothing is
    said about it when the job has more slots than can be drawn.
    """
    past = latest_slots(job, start, now, PAST_MARKS + 1)
    cut = len(past) > PAST_MARKS
    if cut:
        past = past[1:]
        start = past[0] - timedelta(seconds=1)  # the part that is drawn begins here
    found: dict[datetime, dict] = {}
    for slot in past:
        if judged_until is not None and slot + job.grace > judged_until:
            status = "waiting"  # its time has come, and nobody has judged it yet
        else:
            status = "none"  # from before this job was watched, or never promised to its machine
        found[slot] = {"at": slot.isoformat(), "status": status, "scheduled": True, "run": None}
    for slot in slots_between(job, now, end, AHEAD_MARKS):
        found[slot] = {"at": slot.isoformat(), "status": "upcoming", "scheduled": True, "run": None}
    outside: list[tuple[datetime, dict]] = []
    before = None
    for row in rows:
        run = public_run(job, row, now)
        status = "stuck" if run["overdue"] else row["status"]
        slot = row.get("scheduled_for")
        at = datetime.fromisoformat(slot or row["started_at"]).astimezone(UTC)
        if at <= start:
            before = before or status  # behind the drawn part: the newest of these says how it stood
            continue
        if at > end:
            continue
        mark = {"at": at.isoformat(), "status": status, "scheduled": slot is not None, "run": run}
        if slot is None:
            outside.append((at, mark))
        elif found.get(at, {}).get("run") is None:  # a slot tried twice: its newest run stands for it
            found[at] = mark
    if cut:
        before = None  # how it stood at the start of the window is not among what was read
    elif before is None and earlier is not None:
        before = "stuck" if _overdue(job, earlier, now) else earlier["status"]
    drawn = sorted([*found.items(), *outside], key=lambda pair: pair[0])
    return {"key": job.key, "before": before, "marks": [mark for _, mark in drawn]}


@router.get("/api/jobs/timeline", response_model=JobTimeline)
async def timeline(
    request: Request,
    response: Response,
    span: Literal["day", "week"] = "day",
    _: Principal = Depends(require_admin),
) -> dict:
    """Every job's slots over the last day or week, and the ones that come next."""
    response.headers.update(_NO_STORE)
    back, ahead = SPANS[span]
    store = request.app.state.job_store
    catalog = _catalog(request)
    keys = [job.key for job in catalog.jobs]
    now = datetime.now(UTC)
    start, end = now - back, now + ahead
    # A run may start a little before its slot: reach back that far for the first slot.
    since = start - EARLY
    try:
        states = await store.states()
        runs = await store.recent_runs(keys, WINDOW_RUNS, since=since)
        earlier = await store.last_runs_before(keys, since)
    except StoreUnavailable:
        raise _unavailable() from None

    def judged(job: Job) -> datetime | None:
        state = states.get(job.key)
        return datetime.fromisoformat(state["judged_until"]) if state else None

    return {
        "span": span,
        "from": start.isoformat(),
        "until": end.isoformat(),
        "now": now.isoformat(),
        "jobs": [
            public_lane(
                job,
                runs[job.key],
                earlier[job.key],
                judged(job),
                start,
                end,
                now,
            )
            for job in catalog.jobs
        ],
    }


@router.post("/api/jobs/{key}/runs", status_code=201, response_model=JobRun)
async def report_run(
    key: str,
    request: Request,
    response: Response,
    body: RunReport | None = None,
    _: Principal = Depends(jobs_agent),
) -> dict:
    response.headers.update(_NO_STORE)
    job = _job(_catalog(request), key)
    if job.host == API:
        raise HTTPException(409, "folio 안에서 도는 작업은 folio가 직접 기록합니다")
    body = body or RunReport()
    now = datetime.now(UTC)
    started = _when(body.started_at, now)
    fields: dict = {}
    if body.status is not None:
        finished = max(_when(body.finished_at, now), started)
        fields = {"status": body.status, "finished_at": finished.isoformat(), **_result(body)}
    try:
        row = await request.app.state.job_store.open_run(job, started, body.host, **fields)
    except StoreUnavailable:
        raise _unavailable() from None
    return public_run(job, row, now)


@router.patch("/api/jobs/{key}/runs/{run_id}", response_model=JobRun)
async def finish_run(
    key: str,
    run_id: str,
    body: FinishRun,
    request: Request,
    response: Response,
    _: Principal = Depends(jobs_agent),
) -> dict:
    response.headers.update(_NO_STORE)
    job = _job(_catalog(request), key)
    try:
        canonical = str(uuid.UUID(run_id))
    except ValueError:
        raise HTTPException(404, "실행 기록을 찾을 수 없습니다") from None
    now = datetime.now(UTC)
    try:
        row = await request.app.state.job_store.finish_run(job.key, canonical, body.status, _when(body.finished_at, now), **_result(body))
    except StoreUnavailable:
        raise _unavailable() from None
    if row is None:
        raise HTTPException(409, "이미 끝났거나 없는 실행입니다")
    return public_run(job, row, now)


@router.post("/api/job-hosts/{host}/heartbeat", status_code=204)
async def heartbeat(
    host: str,
    request: Request,
    body: Heartbeat | None = None,
    _: Principal = Depends(jobs_agent),
) -> Response:
    """A machine says it is alive, after it has sent every run it had not yet reported."""
    if host not in _catalog(request).hosts_by_key:
        raise HTTPException(404, "작업표에 없는 컴퓨터입니다")
    body = body or Heartbeat()
    try:
        await request.app.state.job_store.heartbeat(host, datetime.now(UTC), body.version, body.manifest, body.busy)
    except StoreUnavailable:
        raise _unavailable() from None
    return Response(status_code=204, headers=_NO_STORE)
