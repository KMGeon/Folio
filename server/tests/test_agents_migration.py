"""alembic 0007: app.agents starts with exactly the names the address book had (real DB)."""

import uuid
from datetime import UTC, datetime

import psycopg
import pytest
from alembic import command
from psycopg.conninfo import conninfo_to_dict

from folio_server.auth import service as auth
from folio_server.auth.tokens import SCOPE_MEMORY
from folio_server.db.engine import Database
from folio_server.db.migrate import alembic_config, current_revision, head_revision, migrate
from folio_server.inbox.repo import InboxStore


@pytest.fixture
def old_url(database_url):
    """A database of its own, at 0006."""
    name = f"agents_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(f"create database {name}")
    try:
        p = conninfo_to_dict(database_url)
        url = f"postgresql://{p['user']}:{p['password']}@{p['host']}:{p['port']}/{name}"  # allow-secret
        command.upgrade(alembic_config(url), "0006")
        yield url
    finally:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute(f"drop database if exists {name} with (force)")


async def _names_from_tokens(db: Database, account_id: str) -> list[str]:
    """The address book of 0006: the names on the account's live memory tokens."""
    names = {(t.agent or "").strip() for t in await auth.agent_tokens(db, account_id) if SCOPE_MEMORY in t.scopes}
    return sorted(names - {"", "me"})


async def test_the_address_book_is_the_same_after_the_upgrade(old_url):
    early, late = datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 20, tzinfo=UTC)
    memory, jobs = ["memory"], ["jobs:report"]
    with psycopg.connect(old_url, autocommit=True) as conn:
        conn.execute("alter table app.api_tokens alter column scopes drop not null")  # a token from before scopes has no list

        def account(handle: str) -> str:
            sql = "insert into app.accounts (handle, memory_account) values (%s, %s) returning id"
            return str(conn.execute(sql, (handle, handle)).fetchone()[0])

        def token(acc: str, agent: str | None, scopes: list[str] | None, used: datetime | None = None, revoked: bool = False) -> str:
            row = conn.execute(
                "insert into app.api_tokens (account_id, name, agent, prefix, token_hash, scopes, last_used_at, revoked_at)"
                " values (%s, 't', %s, 'folio_test', %s, %s, %s, case when %s then now() end) returning id",
                (acc, agent, uuid.uuid4().hex * 2, scopes, used, revoked),
            ).fetchone()
            return str(row[0])

        owner, friend = account("owner"), account("friend")
        laptop = token(owner, "laptop", memory, early)
        token(owner, "home-server", memory, early)
        busy = token(owner, "home-server", [*memory, *jobs], late)
        token(owner, "home-server", memory)
        token(owner, "home-server", memory, datetime(2026, 12, 30, tzinfo=UTC), revoked=True)
        token(owner, "revoked-bot", memory, late, revoked=True)
        token(owner, "jobs-bot", jobs, late)
        old = token(owner, "research-bot", None, early)
        spaced = token(owner, "\u3000\u00a0Research Bot 2\t\n", memory, early)
        token(owner, "never-used", memory)
        token(owner, "me", memory, late)
        token(owner, " me ", memory, late)
        for blank in ("", "   ", "\t\u3000", None):
            token(owner, blank, memory, late)
        theirs = token(friend, "laptop", memory, late)

    db = Database(old_url)
    try:
        before = {a: await _names_from_tokens(db, a) for a in (owner, friend)}
        assert before == {owner: ["Research Bot 2", "home-server", "laptop", "never-used", "research-bot"], friend: ["laptop"]}
        migrate(old_url)
        after = {a: [x.name for x in await InboxStore(db).agent_names(a)] for a in (owner, friend)}
        assert after == before
    finally:
        await db.close()

    with psycopg.connect(old_url, autocommit=True) as conn:
        rows = conn.execute("select account_id::text, name, last_seen_at, last_token_id::text, tool, retired_at from app.agents").fetchall()
    assert set(rows) == {
        (owner, "laptop", early, laptop, None, None),
        (owner, "home-server", late, busy, None, None),
        (owner, "research-bot", early, old, None, None),
        (owner, "Research Bot 2", early, spaced, None, None),
        (owner, "never-used", None, None, None, None),
        (friend, "laptop", late, theirs, None, None),
    }


def test_downgrade_then_upgrade(old_url):
    migrate(old_url)
    command.downgrade(alembic_config(old_url), "0006")
    assert current_revision(old_url) == "0006"
    migrate(old_url)
    assert current_revision(old_url) == head_revision()
