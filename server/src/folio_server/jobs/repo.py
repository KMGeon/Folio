"""app.job_* tables behind the scheduled jobs: runs, each job's state, each machine's state.

Rows come back as plain dicts with ISO time strings (shared/rows.py): watch.py and the router
read them the way they read the old PostgREST answers.
"""

import asyncio
import uuid
from datetime import datetime

from sqlalchemy import Table, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from folio_server.db.engine import Database
from folio_server.db.models import JobHost, JobRun, JobState
from folio_server.jobs.table import Job, slot_for
from folio_server.shared.errors import StoreConflict
from folio_server.shared.rows import obj_dict

RECENT = 20  # runs shown per job
_TIME_FIELDS = ("started_at", "finished_at", "scheduled_for")


def _values(fields: dict) -> dict:
    """Times may come as ISO strings (the reports) or datetimes; the columns want datetimes."""
    out = dict(fields)
    for k in _TIME_FIELDS:
        if isinstance(out.get(k), str):
            out[k] = datetime.fromisoformat(out[k])
    return out


def _table(name: str) -> Table:
    tables: dict[str, Table] = {"job_states": JobState.__table__, "job_hosts": JobHost.__table__}  # type: ignore[dict-item]
    return tables[name]


class JobStore:
    def __init__(self, db: Database):
        self._db = db

    # ---------- runs ----------

    async def _insert_run(self, row: dict) -> dict:
        async with self._db.tx() as s:
            run = await s.scalar(pg_insert(JobRun).values(**_values(row)).returning(JobRun))
            assert run is not None
            return obj_dict(run)

    async def open_run(self, job: Job, started_at: datetime, host: str | None, **fields) -> dict:
        """Records a run that started at `started_at`, on its slot when that slot is still free.

        Without `status` in `fields` the run is left running; with it, the run is recorded whole.
        """
        row = {"job": job.key, "host": host, "started_at": started_at, **fields}
        slot = slot_for(job, started_at)
        if slot is not None:
            # A slot written off as missed: this is the late news of it, whatever the outcome.
            # Asked first, because a failed run would not collide with the missed row (the
            # one-per-slot rule leaves failed rows out) and both would stay.
            late = await self._replace_missed(job.key, slot, row)
            if late is not None:
                return late
            try:
                return await self._insert_run({**row, "scheduled_for": slot})
            except StoreConflict:
                # Taken since we asked: by the missed mark (replace it), or by another run.
                late = await self._replace_missed(job.key, slot, row)
                if late is not None:
                    return late
        # Outside the schedule, or a second run in a slot that already has one.
        return await self._insert_run(row)

    async def _replace_missed(self, job: str, slot: datetime, row: dict) -> dict | None:
        async with self._db.tx() as s:
            run = await s.scalar(
                update(JobRun)
                .where(JobRun.job == job, JobRun.scheduled_for == slot, JobRun.status == "missed")
                .values(**_values({"status": "running", "finished_at": None, **row}))
                .returning(JobRun)
            )
            return obj_dict(run) if run else None

    async def finish_run(self, job: str, run_id: str, status: str, finished_at: datetime, **fields) -> dict | None:
        """Ends a run that is still running; None when there is no such run."""
        async with self._db.tx() as s:
            run = await s.scalar(
                update(JobRun)
                .where(JobRun.id == uuid.UUID(run_id), JobRun.job == job, JobRun.status == "running")
                .values(**_values({"status": status, "finished_at": finished_at, **fields}))
                .returning(JobRun)
            )
            return obj_dict(run) if run else None

    async def recent_runs(self, jobs: list[str], limit: int = RECENT, since: datetime | None = None) -> dict[str, list[dict]]:
        """The newest runs of each job, newest first; with `since`, only those that started then or later."""

        async def one(job: str) -> list[dict]:
            q = select(JobRun).where(JobRun.job == job)
            if since is not None:
                q = q.where(JobRun.started_at >= since)
            async with self._db.tx() as s:
                rows = await s.scalars(q.order_by(JobRun.started_at.desc(), JobRun.id).limit(limit))
                return [obj_dict(r) for r in rows]

        found = await asyncio.gather(*(one(job) for job in jobs))
        return dict(zip(jobs, found, strict=True))

    async def last_runs_before(self, jobs: list[str], before: datetime) -> dict[str, dict | None]:
        """Each job's newest run that started before `before`; None for a job that has none."""

        async def one(job: str) -> dict | None:
            async with self._db.tx() as s:
                run = await s.scalar(
                    select(JobRun).where(JobRun.job == job, JobRun.started_at < before).order_by(JobRun.started_at.desc()).limit(1)
                )
                return obj_dict(run) if run else None

        found = await asyncio.gather(*(one(job) for job in jobs))
        return dict(zip(jobs, found, strict=True))

    async def slot_has_run(self, job: str, slot: datetime) -> bool:
        async with self._db.tx() as s:
            return (await s.scalar(select(JobRun.id).where(JobRun.job == job, JobRun.scheduled_for == slot).limit(1))) is not None

    async def insert_missed(self, job: str, slot: datetime) -> bool:
        """Writes down that nobody showed up for `slot`. False when the slot got a row meanwhile."""
        try:
            await self._insert_run({"job": job, "status": "missed", "scheduled_for": slot, "started_at": slot})
        except StoreConflict:
            return False
        return True

    async def delete_runs_before(self, before: datetime) -> None:
        async with self._db.tx() as s:
            await s.execute(delete(JobRun).where(JobRun.started_at < before))

    # ---------- each job's state ----------

    async def states(self) -> dict[str, dict]:
        async with self._db.tx() as s:
            return {r.job: obj_dict(r) for r in await s.scalars(select(JobState))}

    async def ensure_states(self, jobs: list[str], now: datetime) -> None:
        """A job seen for the first time is watched from now on, not from before."""
        if not jobs:
            return
        async with self._db.tx() as s:
            await s.execute(
                pg_insert(JobState).values([{"job": job, "state_since": now, "judged_until": now} for job in jobs]).on_conflict_do_nothing()
            )

    async def set_state(self, job: str, old: str, new: str, since: datetime, detail: str | None) -> bool:
        """Moves the state only if it is still `old`; False when someone else moved it."""
        async with self._db.tx() as s:
            done = await s.scalar(
                update(JobState)
                .where(JobState.job == job, JobState.state == old)
                .values(state=new, state_since=since, detail=detail)
                .returning(JobState.job)
            )
            return done is not None

    async def set_judged(self, job: str, until: datetime) -> None:
        async with self._db.tx() as s:
            await s.execute(update(JobState).where(JobState.job == job).values(judged_until=until))

    # ---------- each machine's state ----------

    async def hosts(self) -> dict[str, dict]:
        async with self._db.tx() as s:
            return {r.host: obj_dict(r) for r in await s.scalars(select(JobHost))}

    async def ensure_hosts(self, hosts: list[str], now: datetime) -> None:
        if not hosts:
            return
        async with self._db.tx() as s:
            await s.execute(pg_insert(JobHost).values([{"host": host, "state_since": now} for host in hosts]).on_conflict_do_nothing())

    async def heartbeat(self, host: str, at: datetime, version: int | None, manifest: str | None, busy: list[str]) -> None:
        """`busy`: jobs running there right now whose start could not be reported."""
        stmt = pg_insert(JobHost).values(host=host, last_seen_at=at, version=version, manifest=manifest, busy=busy)
        stmt = stmt.on_conflict_do_update(
            index_elements=[JobHost.host],
            set_={
                "last_seen_at": stmt.excluded.last_seen_at,
                "version": stmt.excluded.version,
                "manifest": stmt.excluded.manifest,
                "busy": stmt.excluded.busy,
            },
        )
        async with self._db.tx() as s:
            await s.execute(stmt)
            # Only the first heartbeat ever finds this empty.
            await s.execute(update(JobHost).where(JobHost.host == host, JobHost.first_seen_at.is_(None)).values(first_seen_at=at))

    async def set_host_state(self, host: str, old: str, new: str, since: datetime, detail: str | None) -> bool:
        async with self._db.tx() as s:
            done = await s.scalar(
                update(JobHost)
                .where(JobHost.host == host, JobHost.state == old)
                .values(state=new, state_since=since, detail=detail)
                .returning(JobHost.host)
            )
            return done is not None

    # ---------- shared ----------

    async def mark_notified(self, table: str, column: str, key: str, old: str, new: str) -> bool:
        """Remembers that the mail about state `new` went out. `table` is job_states or job_hosts."""
        t = _table(table)
        async with self._db.tx() as s:
            done = await s.execute(
                update(t).where(t.c[column] == key, t.c.notified_state == old).values(notified_state=new).returning(t.c[column])
            )
            return done.first() is not None

    async def forget(self, jobs: list[str], hosts: list[str]) -> None:
        """Drops the state of jobs and machines that are no longer in the job table."""
        async with self._db.tx() as s:
            await s.execute(delete(JobState).where(JobState.job.not_in(jobs)))
            await s.execute(delete(JobHost).where(JobHost.host.not_in(hosts)))
