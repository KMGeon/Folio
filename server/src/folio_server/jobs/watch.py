"""Looks at every scheduled job once a minute: did it run when it should have, and how did it go.

A job is ok, failed, missed or stuck; a machine is ok or lost. The states live in
the database. A mail goes out when a state changes, once, and the next one only
when it changes again.

"Missed" is said only when it can be known:
- a machine's slot is judged once that machine has been heard from after the
  slot's deadline. A silent machine is "lost" (one mail) and its jobs wait: the
  wrapper keeps what it could not report and sends it when the machine is back;
- a slot from before a machine first connected was never promised;
- a job the machine says is running, its start still unreported, waits too, and
  so does a job inside folio whose start could not be recorded;
- silence while folio itself was not listening (down, or just started) proves
  nothing about a machine: what was known about it stays until folio has
  listened long enough.
"""

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import FastAPI

from folio_server.jobs.alerts import HOST_LABELS, JOB_LABELS, MailError, compose
from folio_server.jobs.catalog import Catalog
from folio_server.jobs.table import API, Job, slots_between
from folio_server.jobs.units import HEARTBEAT_SECONDS

logger = logging.getLogger(__name__)

# Two heartbeats in a row may fail before a machine counts as lost.
HOST_SILENCE = timedelta(seconds=2 * HEARTBEAT_SECONDS + 120)
STUCK_MARGIN = timedelta(minutes=5)  # for the report of the end to arrive
HEALTH_RUNS = 5  # newest runs looked at for a job's state
MAX_SLOTS = 60  # slots judged per job in one look; the rest wait a minute
WRITE_EVERY = timedelta(minutes=10)  # how far "judged until" may lag in the database
# Looks come a minute apart. A longer pause means folio was not listening in between.
WATCH_GAP = timedelta(minutes=3)


def _at(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _maybe_at(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _clock(at: datetime, zone: str) -> str:
    return at.astimezone(ZoneInfo(zone)).strftime("%m-%d %H:%M")


def span(length: timedelta) -> str:
    """ "45분", "2시간 10분", "3일 4시간"."""
    minutes = max(1, int(length.total_seconds() // 60))
    days, rest = divmod(minutes, 1440)
    hours, minutes = divmod(rest, 60)
    if days:
        return f"{days}일 {hours}시간" if hours else f"{days}일"
    if hours:
        return f"{hours}시간 {minutes}분" if minutes else f"{hours}시간"
    return f"{minutes}분"


def health_of(job: Job, runs: list[dict], now: datetime, zone: str) -> tuple[str, str | None]:
    """A job's state and what to say about it, with times in `zone`. `runs` are newest first, missed slots included."""
    for run in runs:
        started = _at(run["started_at"])
        if run["status"] == "running":
            if now - started > job.budget() + STUCK_MARGIN:
                limit = span(job.budget())
                return "stuck", f"{_clock(started, zone)}에 시작한 실행이 제한 시간({limit})을 넘겨도 끝났다는 소식이 없습니다."
            continue  # still going: the state is what came before it
        if run["status"] == "missed":
            slot = _at(run["scheduled_for"])
            return "missed", f"{_clock(slot, zone)}에 돌아야 했는데 시작했다는 소식이 없습니다."
        if run["status"] == "failed":
            said = run.get("error") or run.get("summary") or f"종료 코드 {run.get('exit_code')}"
            return "failed", f"{_clock(started, zone)}에 시작한 실행이 실패했습니다.\n{said}"
        return "ok", None
    return "ok", None


async def _rows(read, ensure, keys: list[str], now: datetime) -> dict[str, dict]:
    rows = await read()
    missing = [key for key in keys if key not in rows]
    if missing:
        await ensure(missing, now)
        rows = await read()
    return rows


async def _move(change, key: str, row: dict, new: str, detail: str | None, now: datetime, labels) -> None:
    """Writes a changed state. Skips quietly when another process changed it first."""
    old = row["state"]
    if new == old:
        return
    if new == "ok":
        lasted = span(now - _at(row["state_since"]))
        detail = f"다시 정상입니다. {labels.get(old, old)} 상태가 {lasted} 동안 이어졌습니다."
    if await change(key, old, new, now, detail):
        row.update(state=new, state_since=now.isoformat(), detail=detail)
        logger.info("job_watch_state key=%s from=%s to=%s", key, old, new)


async def _judge_hosts(store, catalog: Catalog, hosts: dict[str, dict], now: datetime, listening_since: datetime) -> None:
    for host in catalog.hosts:
        row = hosts[host.key]
        seen = _maybe_at(row["last_seen_at"])
        if seen is None:
            continue  # never connected: nothing was promised yet
        if now - seen <= HOST_SILENCE:
            new, detail = "ok", None
        elif now - listening_since > HOST_SILENCE:
            new = "lost"
            detail = f"{_clock(seen, catalog.timezone)} 이후로 연락이 없습니다. 이 컴퓨터의 작업은 연락이 돌아올 때까지 판단을 미룹니다."
        else:
            # Silent, but folio has not listened that long itself (it was down, or just
            # started): a heartbeat may have been sent and not received. What was known
            # stays, so a machine that is lost is not mailed as back and then as lost again.
            continue
        await _move(store.set_host_state, host.key, row, new, detail, now, HOST_LABELS)


async def _keep_up(store, key: str, state: dict, now: datetime) -> None:
    """Nothing is expected of this job right now: do not let slots pile up for later."""
    if now - _at(state["judged_until"]) >= WRITE_EVERY:
        await store.set_judged(key, now)
        state["judged_until"] = now.isoformat()


async def _judge_slots(store, job: Job, state: dict, hosts: dict[str, dict], now: datetime, unreported: set[str]) -> bool:
    """Writes a missed row for every slot whose deadline passed with no run. True if any was written.

    `unreported`: jobs running inside this process whose start could not be recorded.
    """
    judged_until = _at(state["judged_until"])
    host = None if job.host == API else hosts[job.host]
    seen = _maybe_at(host["last_seen_at"]) if host else None
    first_seen = _maybe_at(host["first_seen_at"]) if host else None
    if host is not None and (seen is None or first_seen is None):
        # Never connected, or its first heartbeat is only half written (two requests, the
        # second sets "first seen"): nothing was promised yet.
        await _keep_up(store, job.key, state, now)
        return False
    # Running right now with its start unreported: it may have run and not told us yet.
    busy = unreported if host is None else (host.get("busy") or ())
    # Deadline (slot + grace) later than what was judged, and already past.
    pending = slots_between(job, judged_until - job.grace, now - job.grace, MAX_SLOTS)
    new_until = now if len(pending) < MAX_SLOTS else pending[-1] + job.grace
    wrote = False
    for slot in pending:
        deadline = slot + job.grace
        if first_seen is not None and slot <= first_seen:
            continue  # before this machine first connected: never promised
        if (seen is not None and seen < deadline) or job.key in busy:
            # The machine was not heard from since the deadline, or the job is still running:
            # this slot and the ones after it wait.
            new_until = deadline - timedelta(seconds=1)
            break
        if not await store.slot_has_run(job.key, slot):
            wrote = await store.insert_missed(job.key, slot) or wrote
    new_until = max(new_until, judged_until)
    if (pending and new_until > judged_until) or new_until - judged_until >= WRITE_EVERY:
        await store.set_judged(job.key, new_until)
        state["judged_until"] = new_until.isoformat()
    return wrote


async def _notify(app: FastAPI, kind: str, key: str, name: str, row: dict) -> None:
    mailer = app.state.mailer
    if row["state"] == row["notified_state"] or mailer is None:
        return
    # What this process already mailed. If writing "notified" failed after a mail went out,
    # the next look writes it again without mailing again.
    # Compared as a time: the database writes the same moment in its own way (no trailing zeros).
    sent = (row["state"], _at(row["state_since"]))
    if app.state.alerted.get((kind, key)) != sent:
        subject, body = compose(kind, name, row["state"], row.get("detail"), app.state.settings.public_url)
        try:
            await mailer.send(subject, body)
        except MailError as e:
            logger.warning("job_alert_not_sent key=%s reason=%s", key, e)
            return  # tried again at the next look
        app.state.alerted[(kind, key)] = sent
    table, column = ("job_states", "job") if kind == "job" else ("job_hosts", "host")
    await app.state.job_store.mark_notified(table, column, key, row["notified_state"], row["state"])
    row["notified_state"] = row["state"]


async def evaluate(app: FastAPI, now: datetime) -> None:
    store = app.state.job_store
    catalog: Catalog = app.state.catalog
    last = app.state.judged_at
    if last is None or now - last > WATCH_GAP:
        app.state.listening_since = now  # down, or just started: earlier silence proves nothing
    states = await _rows(store.states, store.ensure_states, [job.key for job in catalog.jobs], now)
    hosts = await _rows(store.hosts, store.ensure_hosts, [host.key for host in catalog.hosts], now)
    await _judge_hosts(store, catalog, hosts, now, app.state.listening_since)

    runs = await store.recent_runs([job.key for job in catalog.jobs], HEALTH_RUNS)
    for job in catalog.jobs:
        state = states[job.key]
        if await _judge_slots(store, job, state, hosts, now, app.state.job_unreported):
            runs[job.key] = (await store.recent_runs([job.key], HEALTH_RUNS))[job.key]
        health, detail = health_of(job, runs[job.key], now, catalog.timezone)
        await _move(store.set_state, job.key, state, health, detail, now, JOB_LABELS)

    for host in catalog.hosts:
        await _notify(app, "host", host.key, host.name, hosts[host.key])
    for job in catalog.jobs:
        await _notify(app, "job", job.key, job.name, states[job.key])
    app.state.judged_at = now
