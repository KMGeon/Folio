"""Tests run against a real PostgreSQL (the memory image: PostgreSQL 17 + pgvector + pg_bigm).

A container is started once per test session, unless SERVER_TEST_DATABASE_URL points at a
database to use. Every test starts from empty app.* tables.
"""

import os
import socket
import subprocess
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import psycopg
import pytest
from pydantic import SecretStr

from folio_server.auth.session import COOKIE
from folio_server.auth.tokens import generate_token, hash_token, token_prefix
from folio_server.config import Settings
from folio_server.db.migrate import migrate
from folio_server.jobs.catalog import load_catalog
from folio_server.main import create_app

EXAMPLE_JOBS = str(Path(__file__).resolve().parents[1] / "jobs.example.toml")
CATALOG = load_catalog(EXAMPLE_JOBS)  # the example jobs file: what the tests' app runs with
IMAGE = os.environ.get("SERVER_TEST_IMAGE", "folio-memory-postgres:0.8.7-bigm")
PUBLIC = "https://folio.test"
SERVICE_KEY = "service-key-test"  # allow-secret
TABLES = (
    "app.mem0_compat_calls, app.mem0_events, app.inbox_agent_profiles, app.inbox_webhooks, app.inbox_messages, app.job_runs, app.job_states, app.job_hosts, "
    "app.library_docs, app.login_states, app.login_attempts, app.login_sessions, app.agents, app.api_tokens, app.accounts"
)


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="session")
def database_url():
    if os.environ.get("SERVER_TEST_DATABASE_URL"):
        url = os.environ["SERVER_TEST_DATABASE_URL"]
        migrate(url)
        yield url
        return
    port, name = _free_port(), f"fs-test-{uuid.uuid4().hex[:8]}"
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
            "POSTGRES_DB=folio",
            "-p",
            f"127.0.0.1:{port}:5432",
            IMAGE,
        ],
        check=True,
        capture_output=True,
    )
    url = f"postgresql://postgres:test@127.0.0.1:{port}/folio"  # allow-secret
    try:
        for _ in range(120):
            try:
                with psycopg.connect(url, connect_timeout=2) as c:
                    c.execute("select 1")
                break
            except psycopg.OperationalError:
                time.sleep(0.5)
        migrate(url)
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


@pytest.fixture
def sql(database_url):
    """A plain connection for arranging and checking rows."""
    with psycopg.connect(database_url, autocommit=True) as conn:
        yield conn


@pytest.fixture(autouse=True)
def clean(request):
    if "database_url" not in request.fixturenames and not _uses_db(request):
        yield
        return
    url = request.getfixturevalue("database_url")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"truncate {TABLES} restart identity cascade")  # pyright: ignore[reportArgumentType]
    yield


def _uses_db(request) -> bool:
    return any(name in request.fixturenames for name in ("app", "client", "sql", "make"))


@pytest.fixture
def settings(database_url) -> Settings:
    return Settings(
        server_database_url=SecretStr(database_url),
        migrate_on_start=False,
        google_client_id="client-id.test",
        google_client_secret=SecretStr("google-secret-test"),
        folio_public_url=PUBLIC,
        folio_allowed_emails="owner@example.com, friend@example.com",
        memory_url="http://memory.test",
        memory_service_key=SecretStr(SERVICE_KEY),
        alert_smtp_security="none",
        folio_jobs_file=EXAMPLE_JOBS,
    )


@pytest.fixture
async def app(settings):
    a = create_app(settings, run_scheduler=False)
    async with a.router.lifespan_context(a):
        yield a


@pytest.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=PUBLIC, headers={"Origin": PUBLIC}) as c:
        c.app = app  # type: ignore[attr-defined]
        yield c


class Make:
    """Rows the tests need: accounts, tokens and signed-in browsers."""

    def __init__(self, sql, app):
        self.sql = sql
        self.app = app

    def account(self, handle="owner", role="admin", email=None, google_sub=None, memory_account=None) -> str:
        row = self.sql.execute(
            "insert into app.accounts (handle, role, email, google_sub, memory_account) values (%s, %s, %s, %s, %s) returning id",
            (handle, role, email or f"{handle}@example.com", google_sub, memory_account or handle),
        ).fetchone()
        return str(row[0])

    def token(
        self, account_id, agent=None, scopes=("memory",), name="t", profile=None, reads_shared=True, inject_briefs=True, revoked=False
    ) -> str:
        raw = generate_token()
        self.sql.execute(
            "insert into app.api_tokens (account_id, name, agent, prefix, token_hash, scopes, profile, reads_shared, inject_briefs, revoked_at)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, case when %s then now() end)",
            (account_id, name, agent, token_prefix(raw), hash_token(raw), list(scopes), profile, reads_shared, inject_briefs, revoked),
        )
        if agent and "memory" in scopes:  # as POST /api/tokens does
            self.sql.execute("insert into app.agents (account_id, name) values (%s, %s) on conflict do nothing", (account_id, agent))
        return raw

    async def login(self, account_id) -> dict[str, str]:
        raw = await self.app.state.session_auth.create(account_id)
        return {"Cookie": f"{COOKIE}={raw}"}


@pytest.fixture
def make(sql, app) -> Make:
    return Make(sql, app)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
