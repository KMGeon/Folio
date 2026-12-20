"""Leaves a job_runs row for a job that runs inside folio-server, the way machine jobs report theirs."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from fastapi import FastAPI

logger = logging.getLogger(__name__)

# What a job did: whether it went well, and a line about it.
Outcome = tuple[bool, str]


def _now() -> datetime:
    return datetime.now(UTC)


def host_name(app: FastAPI) -> str:
    slot = app.state.settings.folio_slot
    return f"api-{slot}" if slot else "api"


async def tracked(app: FastAPI, key: str, work: Callable[[], Awaitable[Outcome]]) -> None:
    """Runs `work` and records its start and end. Failing to record never stops the work."""
    store = app.state.job_store
    job = app.state.catalog.jobs_by_key[key]

    async def report(call: Awaitable) -> dict | None:
        try:
            return await call
        except Exception:
            logger.warning("job_report_failed job=%s", key)
            return None

    started = _now()
    run = await report(store.open_run(job, started, host_name(app)))
    unreported = app.state.job_unreported
    if run is None:
        # The look that comes every minute waits for this run instead of calling its slot missed.
        unreported.add(key)

    async def finish(ok: bool, **text) -> None:
        status = "ok" if ok else "failed"
        if run is not None:
            await report(store.finish_run(key, run["id"], status, _now(), **text))
        else:
            # The start could not be recorded: record the whole run now, with the time it
            # really began, so a job that ran is not later called missed.
            await report(store.open_run(job, started, host_name(app), status=status, finished_at=_now().isoformat(), **text))

    try:
        try:
            ok, summary = await work()
        except asyncio.CancelledError:
            await asyncio.shield(finish(False, error="서버가 다시 시작되어 멈췄습니다"))
            raise
        except Exception as e:
            await finish(False, error=f"{type(e).__name__}: 작업 중 문제가 생겼습니다")
            raise
        await finish(ok, summary=summary)
    finally:
        unreported.discard(key)  # only now: the whole run is recorded, or could not be
