"""The clock inside folio-server: starts the jobs that live here, and looks at all jobs once a minute.

Both blue-green copies run this loop; only the live one acts (slot.py). The jobs
of other machines are started by those machines' own schedulers and only report
here (jobs/router.py).
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI

from folio_server.auth import repo as auth_repo
from folio_server.auth import throttle
from folio_server.jobs import slot, watch
from folio_server.jobs.catalog import CLEANUP
from folio_server.jobs.table import EARLY, previous_slot
from folio_server.jobs.track import Outcome, tracked
from folio_server.shared.errors import StoreUnavailable

logger = logging.getLogger(__name__)

TICK_SECONDS = 60.0
FIRST_TICK_SECONDS = 20.0
JOB_RUNS_KEPT = timedelta(days=90)


async def daily_cleanup(app: FastAPI, now: datetime) -> Outcome:
    """Old job records, ended sign-ins, and the state of jobs that left the job table."""
    store = app.state.job_store
    await store.delete_runs_before(now - JOB_RUNS_KEPT)
    catalog = app.state.catalog
    await store.forget([job.key for job in catalog.jobs], [host.key for host in catalog.hosts])
    async with app.state.db.tx() as s:
        removed = await auth_repo.delete_expired(s, now)
        await throttle.delete_old(s, now)
    return True, f"끝난 로그인 {removed}개 정리"


async def _cleanup(app: FastAPI, now: datetime) -> None:
    """Once per slot. A slot that passed while folio was down is still done, late."""
    today = previous_slot(app.state.catalog.jobs_by_key[CLEANUP], now)
    if app.state.cleanup_done == today:
        return
    runs = (await app.state.job_store.recent_runs([CLEANUP], 1))[CLEANUP]
    ran = runs and runs[0]["status"] != "missed" and datetime.fromisoformat(runs[0]["started_at"]) >= today - EARLY
    if not ran:
        await tracked(app, CLEANUP, lambda: daily_cleanup(app, now))
    app.state.cleanup_done = today


INTERNAL = {CLEANUP: _cleanup}


async def _guarded(app: FastAPI, key: str, now: datetime) -> None:
    try:
        await INTERNAL[key](app, now)
    except StoreUnavailable:
        logger.warning("internal_job_store_unavailable job=%s", key)
    except Exception:
        logger.exception("internal_job_failed job=%s", key)


def start_due(app: FastAPI, now: datetime) -> None:
    """Each job in its own task, so a long job does not hold up the others or the watching."""
    for key in INTERNAL:
        task = app.state.job_tasks.get(key)
        if task is None or task.done():
            app.state.job_tasks[key] = asyncio.create_task(_guarded(app, key, now))


async def tick(app: FastAPI, now: datetime) -> None:
    if not slot.is_active(app.state.settings):
        return
    start_due(app, now)
    await watch.evaluate(app, now)


async def loop(app: FastAPI) -> None:
    await asyncio.sleep(FIRST_TICK_SECONDS)
    while True:
        try:
            await tick(app, datetime.now(UTC))
        except StoreUnavailable:
            logger.warning("scheduler_store_unavailable")
        except Exception:
            logger.exception("scheduler_tick_failed")
        await asyncio.sleep(TICK_SECONDS)
