"""`folio-server migrate`: what the deploy controller runs in a one-off container."""

import psycopg
import pytest

from folio_server import cli
from folio_server.db.migrate import SchemaBehind, check_current, head_revision
from folio_server.main import create_app


@pytest.fixture
def fresh_db(database_url):
    """A second, empty database on the same server."""
    admin = psycopg.connect(database_url, autocommit=True)
    admin.execute("drop database if exists fresh_cli")
    admin.execute("create database fresh_cli")
    url = database_url.rsplit("/", 1)[0] + "/fresh_cli"
    yield url
    admin.execute("drop database fresh_cli with (force)")
    admin.close()


def test_migrate_builds_schema_app_and_says_where_it_is(fresh_db, monkeypatch, capsys):
    monkeypatch.setenv("SERVER_DATABASE_URL", fresh_db)
    with pytest.raises(SchemaBehind):
        check_current(fresh_db)
    assert cli.main(["migrate"]) == 0
    assert capsys.readouterr().out.strip() == f"schema app: {head_revision()}"
    check_current(fresh_db)  # now current
    assert cli.main(["migrate"]) == 0  # again: nothing to do, no error
    with psycopg.connect(fresh_db) as c:
        tables = {r[0] for r in c.execute("select table_name from information_schema.tables where table_schema = 'app'")}
    assert {"accounts", "api_tokens", "login_sessions", "inbox_messages", "job_runs", "library_docs", "alembic_version"} <= tables


async def test_the_server_will_not_start_on_a_schema_it_has_not_reached(fresh_db, settings):
    from pydantic import SecretStr

    behind = settings.model_copy(update={"server_database_url": SecretStr(fresh_db), "migrate_on_start": False})
    app = create_app(behind, run_scheduler=False)
    with pytest.raises(SchemaBehind):
        async with app.router.lifespan_context(app):
            pass


def test_a_newer_revision_than_this_code_knows_is_accepted(fresh_db, monkeypatch):
    """The copy still on older code keeps running after the next deploy migrated (expand-only)."""
    monkeypatch.setenv("SERVER_DATABASE_URL", fresh_db)
    cli.main(["migrate"])
    with psycopg.connect(fresh_db, autocommit=True) as c:
        c.execute("update app.alembic_version set version_num = '9999'")
    check_current(fresh_db)
