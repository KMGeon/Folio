"""The timer files generated from the job table say exactly what the table says."""

import json
import plistlib
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.conftest import CATALOG

from folio_server.jobs import units as job_units
from folio_server.jobs.catalog import Catalog
from folio_server.jobs.table import week_pattern
from folio_server.jobs.units import calendar, check, expand, intervals, manifest, render, write

ORACLE = CATALOG.hosts_by_key["oracle"]
MACMINI = CATALOG.hosts_by_key["macmini"]
BACKUP = CATALOG.jobs_by_key["mem0-backup"]
OFFSITE = CATALOG.jobs_by_key["mem0-offsite-backup"]
REPO = Path(__file__).resolve().parents[2]
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def fired_by(values: list[str], zone: str) -> list[tuple[int, int, int]]:
    """Reads OnCalendar values back into (weekday, hour, minute)."""
    fired = set()
    for value in values:
        match = re.fullmatch(r"(?:(\w{3}) )?\*-\*-\* (\d\d):(\d\d):00 (\S+)", value)
        assert match and match[4] == zone, value
        days = [_DAYS.index(match[1])] if match[1] else range(7)
        fired.update((day, int(match[2]), int(match[3])) for day in days)
    return sorted(fired)


SHAPES = [
    "15 3,9,15,21 * * *",
    "30 * * * *",
    "0 4 * * 1",
    "0 9 * * 1-5",
    "*/20 8-18 * * *",
    "0 0 * * 0",
    "5,35 * * * *",
]


@pytest.mark.parametrize("cron", SHAPES)
def test_systemd_calendar_fires_exactly_when_the_cron_does(cron):
    job = replace(BACKUP, cron=cron)
    assert fired_by(calendar(job), job.tz) == week_pattern(job, job.tz)


@pytest.mark.parametrize("cron", SHAPES)
def test_launchd_intervals_fire_exactly_when_the_cron_does(cron):
    job = replace(OFFSITE, cron=cron)
    assert expand(intervals(job, MACMINI)) == week_pattern(job, MACMINI.tz)


def test_launchd_intervals_are_as_short_as_they_can_be():
    assert intervals(OFFSITE, MACMINI) == [{"Minute": 30}]
    daily = replace(OFFSITE, cron="15 3,21 * * *")
    assert intervals(daily, MACMINI) == [{"Hour": 3, "Minute": 15}, {"Hour": 21, "Minute": 15}]
    # launchd counts Sunday as 0, so Monday is 1.
    assert intervals(replace(OFFSITE, cron="0 4 * * 1"), MACMINI) == [{"Weekday": 1, "Hour": 4, "Minute": 0}]
    assert intervals(replace(OFFSITE, cron="0 4 * * 0"), MACMINI) == [{"Weekday": 0, "Hour": 4, "Minute": 0}]


def test_systemd_units_for_the_oracle_machine():
    units = job_units.systemd_units(CATALOG, ORACLE)
    assert sorted(units) == [
        "folio-job-heartbeat.service",
        "folio-job-heartbeat.timer",
        "folio-job-mem0-backup.service",
        "folio-job-mem0-backup.timer",
        "folio-job-mem0-consolidate.service",
        "folio-job-mem0-consolidate.timer",
    ]
    service = units["folio-job-mem0-backup.service"]
    assert service.startswith(job_units.HEADER)
    assert "User=deploy" in service and "Type=oneshot" in service
    assert "Environment=FOLIO_URL=http://127.0.0.1:8899" in service
    assert "Environment=FOLIO_HOST=oracle" in service
    assert (
        "ExecStart=/opt/folio/bin/folio-job run mem0-backup --timeout 1800 --retries 2"
        " --retry-delay 300 --log /opt/folio/mem0/backups/backup.log"
        " -- /opt/folio/mem0/backup.sh\n"
    ) in service
    # Three attempts of 30 minutes, two waits of 5, and 5 minutes for the wrapper itself.
    assert "TimeoutStartSec=6300" in service

    timer = units["folio-job-mem0-backup.timer"]
    assert timer.count("OnCalendar=") == 4
    assert "OnCalendar=*-*-* 21:15:00 Asia/Seoul" in timer
    assert "Persistent=true" in timer and "WantedBy=timers.target" in timer

    beat = units["folio-job-heartbeat.service"]
    assert "ExecStart=/opt/folio/bin/folio-job heartbeat" in beat
    assert f"Environment=FOLIO_JOBS_MANIFEST={manifest(CATALOG, ORACLE)}" in beat
    assert "OnCalendar=*:0/5" in units["folio-job-heartbeat.timer"]


def test_launchd_agents_for_the_mac_mini():
    agents = {name: plistlib.loads(body) for name, body in job_units.launchd_agents(CATALOG, MACMINI).items()}
    assert sorted(agents) == [
        "kr.ai.folio.job.heartbeat.plist",
        "kr.ai.folio.job.mem0-offsite-backup.plist",
    ]
    job = agents["kr.ai.folio.job.mem0-offsite-backup.plist"]
    assert job["Label"] == "kr.ai.folio.job.mem0-offsite-backup"
    assert job["ProgramArguments"] == [
        "/Users/example/bin/folio-job",
        "run",
        "mem0-offsite-backup",
        "--timeout",
        "1800",
        "--retries",
        "0",
        "--retry-delay",
        "300",
        "--log",
        "/Users/example/mem0-backup/logs/backup.log",
        "--",
        "/Users/example/mem0-backup/backup.sh",
    ]
    assert job["StartCalendarInterval"] == [{"Minute": 30}]
    assert job["EnvironmentVariables"]["FOLIO_URL"] == "https://folio.example.com"
    assert job["EnvironmentVariables"]["FOLIO_HOST"] == "macmini"
    assert "RunAtLoad" not in job  # loading the agent must not start a backup

    beat = agents["kr.ai.folio.job.heartbeat.plist"]
    assert beat["ProgramArguments"] == ["/Users/example/bin/folio-job", "heartbeat"]
    assert beat["StartInterval"] == 300 and beat["RunAtLoad"] is True
    assert beat["EnvironmentVariables"]["FOLIO_JOBS_MANIFEST"] == manifest(CATALOG, MACMINI)


def test_manifest_changes_only_when_what_is_installed_would_change(monkeypatch):
    before = manifest(CATALOG, ORACLE)
    assert before == manifest(CATALOG, ORACLE) and re.fullmatch(r"[0-9a-f]{16}", before)
    assert manifest(CATALOG, MACMINI) != before

    def with_job(job):
        return manifest(Catalog(CATALOG.hosts, tuple(job if j.key == job.key else j for j in CATALOG.jobs)), ORACLE)

    assert with_job(replace(BACKUP, timeout=BACKUP.timeout * 2)) != before
    assert with_job(replace(BACKUP, cron="15 4 * * *")) != before
    assert with_job(replace(BACKUP, retries=0)) != before
    # The name and the grace live on the folio side only: nothing to reinstall.
    assert with_job(replace(BACKUP, name="다른 이름", grace=BACKUP.grace * 2)) == before
    monkeypatch.setattr(job_units, "WRAPPER_VERSION", job_units.WRAPPER_VERSION + 1)
    assert with_job(BACKUP) != before


def test_the_wrapper_version_is_the_one_the_wrapper_itself_reports():
    script = (REPO / "server" / "host" / "folio-job").read_text("utf-8")
    assert re.search(r"^VERSION=(\d+)$", script, re.M)[1] == str(job_units.WRAPPER_VERSION)


@pytest.mark.parametrize(
    "job,host,reason",
    [
        (replace(BACKUP, cron="0 4 1 * *"), ORACLE, "only minute, hour and weekday"),
        (replace(BACKUP, cron="0 4 * 6 *"), ORACLE, "only minute, hour and weekday"),
        (replace(BACKUP, cron="0 4 * *"), ORACLE, "only minute, hour and weekday"),
        (replace(BACKUP, command=("backup.sh",)), ORACLE, "absolute path"),
        (replace(BACKUP, command=()), ORACLE, "absolute path"),
        (replace(BACKUP, command=("/bin/sh", "-c", "echo $HOME")), ORACLE, "do not quote"),
        (replace(BACKUP, log="/var/log/my backup.log"), ORACLE, "do not quote"),
        (replace(BACKUP, key="heartbeat"), ORACLE, "heartbeat"),
        (replace(OFFSITE, tz="Etc/UTC"), MACMINI, "machine's own zone"),
    ],
)
def test_a_job_the_files_could_not_express_is_refused(job, host, reason):
    with pytest.raises(ValueError, match=reason):
        check(job, host)


def test_write_puts_the_files_and_a_summary_in_a_folder(tmp_path):
    now = datetime(2026, 11, 19, 12, 50, tzinfo=UTC)  # 21:50 in Korea
    info = write(CATALOG, ORACLE, tmp_path / "out", now)
    files = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert files == sorted([*render(CATALOG, ORACLE), "manifest.json"])
    assert json.loads((tmp_path / "out" / "manifest.json").read_text("utf-8")) == info
    assert info["host"] == "oracle" and info["kind"] == "systemd" and info["manifest"] == manifest(CATALOG, ORACLE)
    assert info["wrapper"] == "/opt/folio/bin/folio-job"
    assert info["units"] == sorted(render(CATALOG, ORACLE))
    # What the installer looks for in a hand-written crontab: the programs themselves.
    assert info["commands"] == [
        "/opt/folio/mem0/backup.sh",
        "/opt/folio/mem0/consolidate.sh",
    ]
    backup = next(j for j in info["jobs"] if j["key"] == "mem0-backup")
    assert backup["schedule"] == "매일 03:15, 09:15, 15:15, 21:15"
    assert backup["next"] == ["11-20 03:15", "11-20 09:15", "11-20 15:15"]  # Korean time
