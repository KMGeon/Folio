"""The timer files generated from the job table say exactly what the table says."""

import json
import plistlib
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.conftest import CATALOG, EXAMPLE_JOBS

from folio_server.jobs import units as job_units
from folio_server.jobs.catalog import Catalog
from folio_server.jobs.table import week_pattern
from folio_server.jobs.units import calendar, check, expand, intervals, manifest, render, write

SERVER = CATALOG.hosts_by_key["server1"]
MAC = CATALOG.hosts_by_key["mac1"]
BACKUP = CATALOG.jobs_by_key["folio-backup"]
OFFSITE = CATALOG.jobs_by_key["offsite-backup"]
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
    assert expand(intervals(job, MAC)) == week_pattern(job, MAC.tz)


def test_launchd_intervals_are_as_short_as_they_can_be():
    assert intervals(OFFSITE, MAC) == [{"Minute": 30}]
    daily = replace(OFFSITE, cron="15 3,21 * * *")
    assert intervals(daily, MAC) == [{"Hour": 3, "Minute": 15}, {"Hour": 21, "Minute": 15}]
    # launchd counts Sunday as 0, so Monday is 1.
    assert intervals(replace(OFFSITE, cron="0 4 * * 1"), MAC) == [{"Weekday": 1, "Hour": 4, "Minute": 0}]
    assert intervals(replace(OFFSITE, cron="0 4 * * 0"), MAC) == [{"Weekday": 0, "Hour": 4, "Minute": 0}]


def test_systemd_units_for_a_systemd_machine():
    units = job_units.systemd_units(CATALOG, SERVER)
    assert sorted(units) == [
        "folio-job-disk-check.service",
        "folio-job-disk-check.timer",
        "folio-job-folio-backup.service",
        "folio-job-folio-backup.timer",
        "folio-job-heartbeat.service",
        "folio-job-heartbeat.timer",
    ]
    service = units["folio-job-folio-backup.service"]
    assert service.startswith(job_units.HEADER)
    assert "User=deploy" in service and "Type=oneshot" in service
    assert "Environment=FOLIO_URL=http://127.0.0.1:8899" in service
    assert "Environment=FOLIO_HOST=server1" in service
    assert (
        "ExecStart=/opt/folio/bin/folio-job run folio-backup --timeout 1800 --retries 2"
        " --retry-delay 300 --log /var/log/folio/backup.log"
        " -- /opt/folio/backup.sh\n"
    ) in service
    # Three attempts of 30 minutes, two waits of 5, and 5 minutes for the wrapper itself.
    assert "TimeoutStartSec=6300" in service

    timer = units["folio-job-folio-backup.timer"]
    assert timer.count("OnCalendar=") == 4
    assert "OnCalendar=*-*-* 21:15:00 Asia/Seoul" in timer
    assert "Persistent=true" in timer and "WantedBy=timers.target" in timer

    beat = units["folio-job-heartbeat.service"]
    assert "ExecStart=/opt/folio/bin/folio-job heartbeat" in beat
    assert f"Environment=FOLIO_JOBS_MANIFEST={manifest(CATALOG, SERVER)}" in beat
    assert "OnCalendar=*:0/5" in units["folio-job-heartbeat.timer"]


def test_launchd_agents_for_a_launchd_machine():
    agents = {name: plistlib.loads(body) for name, body in job_units.launchd_agents(CATALOG, MAC).items()}
    assert sorted(agents) == [
        "kr.ai.folio.job.heartbeat.plist",
        "kr.ai.folio.job.offsite-backup.plist",
    ]
    job = agents["kr.ai.folio.job.offsite-backup.plist"]
    assert job["Label"] == "kr.ai.folio.job.offsite-backup"
    assert job["ProgramArguments"] == [
        "/Users/example/bin/folio-job",
        "run",
        "offsite-backup",
        "--timeout",
        "1800",
        "--retries",
        "0",
        "--retry-delay",
        "300",
        "--log",
        "/Users/example/offsite-backup/logs/backup.log",
        "--",
        "/Users/example/offsite-backup/backup.sh",
    ]
    assert job["StartCalendarInterval"] == [{"Minute": 30}]
    assert job["EnvironmentVariables"]["FOLIO_URL"] == "https://folio.example.com"
    assert job["EnvironmentVariables"]["FOLIO_HOST"] == "mac1"
    assert "RunAtLoad" not in job  # loading the agent must not start a backup

    beat = agents["kr.ai.folio.job.heartbeat.plist"]
    assert beat["ProgramArguments"] == ["/Users/example/bin/folio-job", "heartbeat"]
    assert beat["StartInterval"] == 300 and beat["RunAtLoad"] is True
    assert beat["EnvironmentVariables"]["FOLIO_JOBS_MANIFEST"] == manifest(CATALOG, MAC)


def test_manifest_changes_only_when_what_is_installed_would_change(monkeypatch):
    before = manifest(CATALOG, SERVER)
    assert before == manifest(CATALOG, SERVER) and re.fullmatch(r"[0-9a-f]{16}", before)
    assert manifest(CATALOG, MAC) != before

    def with_job(job):
        return manifest(Catalog(CATALOG.hosts, tuple(job if j.key == job.key else j for j in CATALOG.jobs)), SERVER)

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
        (replace(BACKUP, cron="0 4 1 * *"), SERVER, "only minute, hour and weekday"),
        (replace(BACKUP, cron="0 4 * 6 *"), SERVER, "only minute, hour and weekday"),
        (replace(BACKUP, cron="0 4 * *"), SERVER, "only minute, hour and weekday"),
        (replace(BACKUP, command=("backup.sh",)), SERVER, "absolute path"),
        (replace(BACKUP, command=()), SERVER, "absolute path"),
        (replace(BACKUP, command=("/bin/sh", "-c", "echo $HOME")), SERVER, "do not quote"),
        (replace(BACKUP, log="/var/log/my backup.log"), SERVER, "do not quote"),
        (replace(BACKUP, key="heartbeat"), SERVER, "heartbeat"),
        (replace(OFFSITE, tz="Etc/UTC"), MAC, "machine's own zone"),
    ],
)
def test_a_job_the_files_could_not_express_is_refused(job, host, reason):
    with pytest.raises(ValueError, match=reason):
        check(job, host)


def test_write_puts_the_files_and_a_summary_in_a_folder(tmp_path):
    now = datetime(2026, 11, 19, 12, 50, tzinfo=UTC)  # 21:50 in Korea
    info = write(CATALOG, SERVER, tmp_path / "out", now)
    files = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert files == sorted([*render(CATALOG, SERVER), "manifest.json"])
    assert json.loads((tmp_path / "out" / "manifest.json").read_text("utf-8")) == info
    assert info["host"] == "server1" and info["kind"] == "systemd" and info["manifest"] == manifest(CATALOG, SERVER)
    assert info["wrapper"] == "/opt/folio/bin/folio-job"
    assert info["units"] == sorted(render(CATALOG, SERVER))
    # What the installer looks for in a hand-written crontab: the programs themselves.
    assert info["commands"] == [
        "/opt/folio/backup.sh",
        "/opt/folio/disk-check.sh",
    ]
    backup = next(j for j in info["jobs"] if j["key"] == "folio-backup")
    assert backup["schedule"] == "매일 03:15, 09:15, 15:15, 21:15"
    assert backup["next"] == ["11-20 03:15", "11-20 09:15", "11-20 15:15"]
    assert info["shown_in"] == "Asia/Seoul"


def test_the_summary_is_said_in_the_servers_zone_and_the_timers_stay_the_same(tmp_path, monkeypatch, capsys):
    def installed(zone: str) -> tuple[dict, dict[str, bytes]]:
        out = tmp_path / zone.replace("/", "-")
        monkeypatch.setenv("FOLIO_TIMEZONE", zone)
        job_units.main(["--jobs-file", EXAMPLE_JOBS, "--host", "server1", "--out", str(out)])
        capsys.readouterr()
        info = json.loads((out / "manifest.json").read_text("utf-8"))
        return info, {p.name: p.read_bytes() for p in out.iterdir() if p.name != "manifest.json"}

    seoul, seoul_files = installed("Asia/Seoul")
    utc, utc_files = installed("Etc/UTC")
    assert [info["jobs"][0]["schedule"] for info in (seoul, utc)] == [
        "매일 03:15, 09:15, 15:15, 21:15",
        "매일 00:15, 06:15, 12:15, 18:15",
    ]
    assert utc["shown_in"] == "Etc/UTC" and seoul["jobs"][0]["next"] != utc["jobs"][0]["next"]
    assert seoul_files == utc_files and seoul["manifest"] == utc["manifest"]

    monkeypatch.setenv("FOLIO_TIMEZONE", "Mars/Olympus")
    with pytest.raises(SystemExit):
        job_units.main(["--jobs-file", EXAMPLE_JOBS, "--host", "server1", "--out", str(tmp_path)])
    assert "Mars/Olympus" in capsys.readouterr().err
