import os
import socket
import subprocess
import time
import uuid

import psycopg
import pytest

from folio_memory_server import config
from folio_memory_server import container as appmod
from folio_memory_server.db import migrate

SCHEMA = "memory"
IMAGE = os.environ.get("MEMORY_TEST_IMAGE", "folio-memory-postgres:0.8.7-bigm")
TABLES = (
    "memory_worklogs, memory_standups, memory_usage, memory_recalls, memory_jobs, memory_chunks, memory_briefs, memory_brief_agents, memory_profile_evidence, memory_profile_lines, memory_session_extracts, memory_episode_marks, "
    "memory_page_history, memory_pages, memory_cards, memory_runs, memory_episodes, memory_raw_lines, memory_keys, memory_workers"
)


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="session")
def database_url():
    if os.environ.get("MEMORY_TEST_DATABASE_URL"):
        url = os.environ["MEMORY_TEST_DATABASE_URL"]
        migrate(url, SCHEMA)
        yield url
        return
    port, name = _free_port(), f"fm-test-{uuid.uuid4().hex[:8]}"
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            name,
            "-e",
            "POSTGRES_PASSWORD=test",
            "-e",
            "POSTGRES_DB=fm",
            "-p",
            f"127.0.0.1:{port}:5432",
            IMAGE,
        ],
        check=True,
        capture_output=True,
    )
    url = f"postgresql://postgres:test@127.0.0.1:{port}/fm"  # allow-secret
    try:
        for _ in range(120):
            try:
                with psycopg.connect(url, connect_timeout=2) as c:
                    c.execute("select 1")
                break
            except psycopg.OperationalError:
                time.sleep(0.5)
        migrate(url, SCHEMA)
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


@pytest.fixture(scope="session")
def settings(database_url):
    return config.Settings(
        database_url=database_url,
        admin_key="admin-test-key",
        default_account="acct",
        voyage_api_key=None,
        anthropic_api_key=None,
        fake_models=True,
        extract_quiet_seconds=0,
        dream_delay_seconds=0,
        dream_notes_delay_seconds=0,
        db_schema=SCHEMA,
        work_repo_patterns=("acme-*", "globex*"),
        service_key="service-test-key",  # allow-secret
    )


@pytest.fixture(scope="session")
def app(settings):
    a = appmod.build(settings)
    yield a
    a.close()


@pytest.fixture(autouse=True)
def clean(app):
    with app.db.raw_tx() as conn:
        conn.execute("set local folio.purge = 'on'")
        conn.execute(f"truncate {TABLES}, memory_ai_keys, memory_ai_refusals restart identity cascade")
        conn.execute("delete from memory_ai_settings")
        conn.execute("insert into memory_ai_settings (id) values (1)")
        conn.execute("update memory_worklog_since set since = now()")
    yield


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    from folio_memory_server.main import create_app
    from folio_memory_server.shared import state

    state.STATE["app"] = app
    state.STATE["owned"] = False
    with TestClient(create_app()) as c:
        yield c
    state.STATE["app"] = app


@pytest.fixture
def admin_h():
    return {"X-API-Key": "admin-test-key"}  # allow-secret


@pytest.fixture
def make_key(app):
    from folio_memory_server.shared.auth import create_key

    def _make(**kw):
        with app.db.tx() as s:
            _, raw = create_key(s, "acct", kw.pop("name", "k"), **kw)
        return {"X-API-Key": raw}

    return _make
