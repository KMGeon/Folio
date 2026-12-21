"""우편함 버전 동기화의 저장: alembic 0004 (원하는 판 표 + 에이전트 보고 칸)와 InboxStore 함수 (real DB)."""

import uuid

import psycopg
from alembic import command
from psycopg.conninfo import conninfo_to_dict

from folio_server.db.migrate import alembic_config, current_revision, head_revision, migrate


def _exists(url: str, query: str) -> bool:
    with psycopg.connect(url, autocommit=True) as conn:
        return bool(conn.execute(query).fetchone()[0])


def test_migration_0004_downgrade_then_upgrade(database_url):
    """임시 DB 에서: head(0004) → 0003 으로 내리면 표·칸이 사라지고, 다시 올리면 돌아온다."""
    db = f"rel_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(f"create database {db}")
    try:
        p = conninfo_to_dict(database_url)
        url = f"postgresql://{p['user']}:{p['password']}@{p['host']}:{p['port']}/{db}"  # allow-secret
        migrate(url)
        assert head_revision() == "0004" and current_revision(url) == "0004"
        table = "select to_regclass('app.inbox_release') is not null"
        column = (
            "select count(*) = 5 from information_schema.columns where table_schema = 'app' and table_name = 'inbox_agent_profiles'"
            " and column_name in ('version', 'handoff_version', 'checked_at', 'check_ok', 'check_detail')"
        )
        assert _exists(url, table) and _exists(url, column)

        command.downgrade(alembic_config(url), "0003")
        assert current_revision(url) == "0003"
        assert not _exists(url, table)
        no_column = (
            "select count(*) = 0 from information_schema.columns where table_schema = 'app'"
            " and table_name = 'inbox_agent_profiles' and column_name = 'version'"
        )
        assert _exists(url, no_column)

        migrate(url)
        assert current_revision(url) == "0004" and _exists(url, table) and _exists(url, column)
    finally:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute(f"drop database if exists {db} with (force)")


async def test_put_release_upserts_one_row(app, make, sql):
    acc = make.account("mugeon")
    store = app.state.inbox_store
    assert await store.release(acc) is None
    first = await store.put_release(acc, "0.4.0", 1, "web")
    second = await store.put_release(acc, "0.4.1", 2, "mugeon")
    assert sql.execute("select count(*) from app.inbox_release").fetchone()[0] == 1
    got = await store.release(acc)
    assert got == second
    assert (got.plugin_version, got.handoff_version, got.released_by) == ("0.4.1", 2, "mugeon")
    assert got.released_at >= first.released_at


async def test_put_profile_saves_report_and_keeps_role(app, make):
    acc = make.account("mugeon")
    store = app.state.inbox_store
    await store.put_profile(acc, "macmini", {"role": "맥미니"}, "macmini")
    got = await store.put_profile(acc, "macmini", {"version": "0.4.0", "check_ok": True, "check_detail": "정상"}, "macmini")
    assert (got.role, got.version, got.check_ok, got.check_detail) == ("맥미니", "0.4.0", True, "정상")
    assert got.handoff_version is None and got.checked_at is None
    profiles = await store.profiles(acc)
    assert profiles["macmini"].version == "0.4.0"
