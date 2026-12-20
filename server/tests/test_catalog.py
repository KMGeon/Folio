"""The job catalog: jobs inside folio are code, machines and their jobs come from the jobs file."""

import pytest
from pydantic import SecretStr
from tests.conftest import CATALOG

from folio_server.config import Settings
from folio_server.jobs.catalog import CLEANUP, CatalogError, load_catalog, parse_catalog
from folio_server.main import create_app

HOST = {
    "key": "box1",
    "name": "상자",
    "kind": "systemd",
    "tz": "Etc/UTC",
    "ssh": "box1",
    "user": "deploy",
    "wrapper": "/opt/f",
    "url": "http://127.0.0.1:1",
}
JOB = {"key": "backup", "name": "백업", "cron": "0 3 * * *", "tz": "Asia/Seoul", "host": "box1", "command": ["/opt/b.sh"]}


def test_the_example_file_holds_together():
    assert [h.key for h in CATALOG.hosts] == ["oracle", "macmini"]
    assert [j.key for j in CATALOG.jobs] == ["mem0-backup", "mem0-consolidate", "mem0-offsite-backup", "daily-cleanup"]
    backup = CATALOG.jobs_by_key["mem0-backup"]
    assert (backup.timeout.total_seconds(), backup.retries, backup.retry_delay.total_seconds()) == (1800, 2, 300)
    assert CATALOG.jobs_on("macmini")[0].command == ("/Users/example/mem0-backup/backup.sh",)


def test_without_a_jobs_file_only_the_jobs_inside_folio_run():
    empty = load_catalog("")
    assert empty.hosts == () and empty.jobs == (CLEANUP,)


def test_defaults_apply_when_left_out():
    job = parse_catalog({"hosts": [HOST], "jobs": [JOB]}).jobs_by_key["backup"]
    assert (job.grace.total_seconds(), job.timeout.total_seconds(), job.retries, job.log) == (900, 3600, 0, None)


@pytest.mark.parametrize(
    "data,words",
    [
        ({"hosts": [HOST], "jobs": [{**JOB, "host": "nowhere"}]}, "hosts 에 없습니다"),
        ({"hosts": [HOST, HOST]}, "hosts 의 key 가 겹칩니다"),
        ({"hosts": [HOST], "jobs": [JOB, JOB]}, "jobs 의 key 가 겹칩니다"),
        ({"hosts": [HOST], "jobs": [{**JOB, "key": "daily-cleanup"}]}, "folio 안의 작업"),
        ({"hosts": [{**HOST, "key": "api"}]}, "'api'"),
        ({"hosts": [{**HOST, "kind": "cron"}]}, "kind"),
        ({"hosts": [{k: v for k, v in HOST.items() if k != "url"}]}, "'url'"),
        ({"hosts": [HOST], "jobs": [{**JOB, "command": []}]}, "command"),
        ({"hosts": [HOST], "jobs": [{**JOB, "timeout_minutes": 0}]}, "timeout_minutes"),
        ({"hosts": [HOST], "jobs": [{**JOB, "retries": 11}]}, "retries"),
        ({"hosts": [HOST], "machines": []}, "모르는 항목"),
    ],
)
def test_a_file_that_does_not_hold_together_is_refused(data, words):
    with pytest.raises(CatalogError) as e:
        parse_catalog(data)
    assert words in str(e.value)


def test_an_unreadable_or_broken_file_stops_the_start(tmp_path):
    broken = tmp_path / "jobs.toml"
    broken.write_text("[[hosts]\n")
    for path in (str(tmp_path / "missing.toml"), str(broken)):
        with pytest.raises(CatalogError):
            create_app(Settings(server_database_url=SecretStr("postgresql://unused"), folio_jobs_file=path), run_scheduler=False)


async def test_the_app_watches_the_jobs_of_its_file(client):
    assert client.app.state.catalog == CATALOG
