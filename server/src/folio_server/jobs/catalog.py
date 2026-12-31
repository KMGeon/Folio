"""The job catalog: every machine and every scheduled job folio knows about.

The jobs that run inside folio-server are part of the code (internal_jobs). The machines and
the jobs they run are deployment data — host names, users, paths, addresses — so they live in
a TOML file outside the code, named by FOLIO_JOBS_FILE (see server/jobs.example.toml):

    [[hosts]]
    key = "server1"          # [a-z0-9-], also the name the machine reports under
    name = "서버 1"
    kind = "systemd"         # or "launchd"
    tz = "Etc/UTC"
    ssh = "server1"          # how server/host/apply-jobs.sh reaches it
    user = "deploy"
    wrapper = "/opt/folio/bin/folio-job"
    url = "http://127.0.0.1:8899"   # how the machine reaches folio

    [[jobs]]
    key = "backup"
    name = "백업"
    cron = "15 3 * * *"
    tz = "Asia/Seoul"
    host = "server1"
    command = ["/opt/folio/backup.sh"]
    log = "/var/log/folio/backup.log"        # optional
    grace_minutes = 15                       # optional, these four
    timeout_minutes = 60
    retries = 0
    retry_delay_minutes = 5

A file that does not parse or does not hold together stops the start: a job table that is
silently half-read would let missed runs go unseen.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

from folio_server.config import DEFAULT_TIMEZONE
from folio_server.jobs.table import API, Host, Job

KEY = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
KINDS = ("systemd", "launchd")

CLEANUP = "daily-cleanup"


def internal_jobs(timezone: str) -> tuple[Job, ...]:
    """Jobs that live inside folio-server. Their behaviour is code (scheduler.py), so is their
    schedule; it is read in the server's zone (FOLIO_TIMEZONE)."""
    return (Job(key=CLEANUP, name="하루 정리", cron="30 4 * * *", tz=timezone, host=API, grace=timedelta(minutes=30)),)


class CatalogError(ValueError):
    """The jobs file is not one folio can run on."""


@dataclass(frozen=True)
class Catalog:
    hosts: tuple[Host, ...]
    jobs: tuple[Job, ...]
    timezone: str = DEFAULT_TIMEZONE  # the zone schedules and times are said in (FOLIO_TIMEZONE)
    hosts_by_key: dict[str, Host] = field(init=False, repr=False, compare=False)
    jobs_by_key: dict[str, Job] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "hosts_by_key", {h.key: h for h in self.hosts})
        object.__setattr__(self, "jobs_by_key", {j.key: j for j in self.jobs})

    def jobs_on(self, host: str) -> tuple[Job, ...]:
        return tuple(job for job in self.jobs if job.host == host)


def _str(entry: dict, name: str, where: str) -> str:
    value = entry.get(name)
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{where}: '{name}' 가 필요합니다")
    return value.strip()


def _minutes(entry: dict, name: str, default: timedelta, where: str) -> timedelta:
    if name not in entry:
        return default
    value = entry[name]
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise CatalogError(f"{where}: '{name}' 는 1 이상의 정수(분)여야 합니다")
    return timedelta(minutes=value)


def _host(entry: Any, n: int) -> Host:
    where = f"hosts[{n}]"
    if not isinstance(entry, dict):
        raise CatalogError(f"{where}: 표가 아닙니다")
    key = _str(entry, "key", where)
    if not KEY.match(key) or key == API:
        raise CatalogError(f"{where}: key '{key}' 는 소문자·숫자·하이픈이어야 하고 '{API}' 일 수 없습니다")
    kind = _str(entry, "kind", where)
    if kind not in KINDS:
        raise CatalogError(f"{where}: kind 는 {' 또는 '.join(KINDS)} 입니다")
    return Host(
        key=key,
        name=_str(entry, "name", where),
        kind=kind,
        tz=_str(entry, "tz", where),
        ssh=_str(entry, "ssh", where),
        user=_str(entry, "user", where),
        wrapper=_str(entry, "wrapper", where),
        url=_str(entry, "url", where),
    )


def _job(entry: Any, n: int, hosts: dict[str, Host]) -> Job:
    where = f"jobs[{n}]"
    if not isinstance(entry, dict):
        raise CatalogError(f"{where}: 표가 아닙니다")
    key = _str(entry, "key", where)
    if not KEY.match(key):
        raise CatalogError(f"{where}: key '{key}' 는 소문자·숫자·하이픈이어야 합니다")
    host = _str(entry, "host", where)
    if host not in hosts:
        raise CatalogError(f"{where}: host '{host}' 가 hosts 에 없습니다")
    command = entry.get("command")
    if not isinstance(command, list) or not command or not all(isinstance(w, str) and w for w in command):
        raise CatalogError(f"{where}: command 는 비어 있지 않은 문자열 목록이어야 합니다")
    log = entry.get("log")
    if log is not None and (not isinstance(log, str) or not log):
        raise CatalogError(f"{where}: log 는 경로 문자열이어야 합니다")
    retries = entry.get("retries", 0)
    if not isinstance(retries, int) or isinstance(retries, bool) or not 0 <= retries <= 10:
        raise CatalogError(f"{where}: retries 는 0~10 입니다")
    return Job(
        key=key,
        name=_str(entry, "name", where),
        cron=_str(entry, "cron", where),
        tz=_str(entry, "tz", where),
        host=host,
        command=tuple(command),
        log=log,
        grace=_minutes(entry, "grace_minutes", timedelta(minutes=15), where),
        timeout=_minutes(entry, "timeout_minutes", timedelta(hours=1), where),
        retries=retries,
        retry_delay=_minutes(entry, "retry_delay_minutes", timedelta(minutes=5), where),
    )


def parse_catalog(data: dict[str, Any], timezone: str = DEFAULT_TIMEZONE) -> Catalog:
    unknown = set(data) - {"hosts", "jobs"}
    if unknown:
        raise CatalogError(f"모르는 항목: {', '.join(sorted(unknown))}")
    hosts = tuple(_host(e, n) for n, e in enumerate(data.get("hosts", [])))
    by_key = {h.key: h for h in hosts}
    if len(by_key) != len(hosts):
        raise CatalogError("hosts 의 key 가 겹칩니다")
    machine_jobs = tuple(_job(e, n, by_key) for n, e in enumerate(data.get("jobs", [])))
    jobs = machine_jobs + internal_jobs(timezone)
    if len({j.key for j in jobs}) != len(jobs):
        raise CatalogError("jobs 의 key 가 겹칩니다 (folio 안의 작업 key 와도 겹치면 안 됩니다)")
    return Catalog(hosts=hosts, jobs=jobs, timezone=timezone)


def load_catalog(path: str | None, timezone: str = DEFAULT_TIMEZONE) -> Catalog:
    """The catalog from the jobs file; without one, only the jobs inside folio-server."""
    if not path:
        return Catalog(hosts=(), jobs=internal_jobs(timezone), timezone=timezone)
    try:
        data = tomllib.loads(Path(path).read_text("utf-8"))
    except OSError as e:
        raise CatalogError(f"작업 파일을 읽을 수 없습니다: {path} ({type(e).__name__})") from None
    except tomllib.TOMLDecodeError as e:
        raise CatalogError(f"작업 파일이 TOML 이 아닙니다: {path} ({e})") from None
    return parse_catalog(data, timezone)
