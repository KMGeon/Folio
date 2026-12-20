"""Answers of the job routes (`/api/jobs*`), as the OpenAPI document (and the web) see them.

Times are ISO 8601 text, exactly as the routes write them.
"""

from typing import Literal

from pydantic import BaseModel, Field

# How a job stands, as the watcher judged it (watch.py).
JobState = Literal["ok", "failed", "missed", "stuck"]
# `missed` rows stand for a slot nobody showed up for.
RunStatus = Literal["running", "ok", "failed", "missed"]
# How one slot of a schedule went on the timeline.
MarkStatus = Literal["ok", "failed", "missed", "running", "stuck", "waiting", "upcoming", "none"]


class JobRun(BaseModel):
    id: str
    job: str
    status: RunStatus
    overdue: bool = Field(description="Still running long past its limit: its end was never reported")
    scheduled_for: str | None = Field(description="The slot this row stands for; null for a run outside the schedule")
    started_at: str
    finished_at: str | None
    duration_seconds: float | None
    host: str | None
    attempts: int
    exit_code: int | None
    summary: str | None
    error: str | None


class ScheduledJob(BaseModel):
    """A job of the catalog. Every job in the catalog is active."""

    key: str
    name: str
    host: str = Field(description='A machine\'s key, or "api" for a job inside folio-server')
    host_name: str
    schedule: str = Field(description="In words, Korean time")
    state: JobState
    state_since: str | None
    detail: str | None = Field(description="What the last change of state was about")
    running: bool
    next_run_at: str
    last_ok_at: str | None
    runs: list[JobRun] = Field(description="Newest first, missed slots included")


class JobHost(BaseModel):
    """A machine whose own scheduler starts jobs."""

    key: str
    name: str
    state: Literal["ok", "lost"]
    state_since: str | None
    last_seen_at: str | None = Field(description="Null: this machine has never connected")
    version: int | None
    outdated: bool = Field(description="The reporting script on the machine is older than the server expects")
    drift: bool = Field(description="What is installed on the machine is not what the job table says now")


class Alerts(BaseModel):
    enabled: bool
    unsent: int


class JobsOverview(BaseModel):
    checked_at: str
    judged_at: str | None = Field(description="When this copy of the server last looked at every job")
    judging: Literal["ok", "starting", "stale"]
    alerts: Alerts
    hosts: list[JobHost]
    jobs: list[ScheduledJob]


class JobMark(BaseModel):
    at: str = Field(description="Its slot, or its start for a run outside the schedule")
    status: MarkStatus
    scheduled: bool = Field(description="False: a run outside the schedule")
    run: JobRun | None


class JobLane(BaseModel):
    key: str
    before: MarkStatus | None = Field(description="How the job stood where the picture begins; null when unknown")
    marks: list[JobMark]


class JobTimeline(BaseModel):
    span: Literal["day", "week"]
    from_: str = Field(alias="from")
    until: str
    now: str
    jobs: list[JobLane]
