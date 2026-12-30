"""스키마 배치(CONTRACTS §1): 자기 스키마 + public 확장, 예전 배치 옮기기, 슈퍼유저 아닌 계정."""

from __future__ import annotations

import uuid

import psycopg
import pytest
from alembic import command
from psycopg import sql

from folio_memory_server.db import migrate
from folio_memory_server.db.migrate import MOVE_SQL, LegacyLayoutError, alembic_config, ensure_schema, move_to_schema
from folio_memory_server.db.pool import Database


def _other_db(database_url: str, name: str) -> str:
    base, _, _ = database_url.rpartition("/")
    return f"{base}/{name}"


@pytest.fixture
def fresh_db(database_url):
    """같은 Postgres 안에 빈 database를 하나 더 만든다."""
    made: list[str] = []

    def _make() -> str:
        name = f"fm_{uuid.uuid4().hex[:8]}"
        try:
            with psycopg.connect(database_url, autocommit=True) as c:
                c.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
        except psycopg.Error as e:
            pytest.skip(f"cannot create database: {e}")
        made.append(name)
        return _other_db(database_url, name)

    yield _make
    with psycopg.connect(database_url, autocommit=True) as c:
        for name in made:
            c.execute(sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(name)))


def _tables(url: str, schema: str) -> set[str]:
    with psycopg.connect(url) as c:
        return {r[0] for r in c.execute("select tablename from pg_tables where schemaname = %s", (schema,))}


def test_objects_live_in_memory_schema(database_url):
    tables = _tables(database_url, "memory")
    assert {"memory_episodes", "memory_chunks", "memory_jobs", "alembic_version"} <= tables
    assert not {t for t in _tables(database_url, "public") if t.startswith("memory_") or t == "alembic_version"}
    with psycopg.connect(database_url) as c:
        ext = dict(c.execute("select e.extname, n.nspname from pg_extension e join pg_namespace n on n.oid = e.extnamespace").fetchall())
        assert ext["vector"] == "public" and ext["pg_bigm"] == "public"
        assert c.execute(
            "select n.nspname from pg_type t join pg_namespace n on n.oid = t.typnamespace where typname='profile_name'"
        ).fetchone() == ("memory",)


def test_migrate_twice_is_noop(database_url):
    assert migrate(database_url, "memory") == []


def test_move_legacy_public_layout(fresh_db):
    url = fresh_db()
    migrate(url, None)  # 예전 방식: public
    assert "memory_episodes" in _tables(url, "public")
    with psycopg.connect(url) as c:
        c.execute(
            "insert into memory_episodes (account, profile, kind, body, idempotency_key, content_hash) values ('a','personal','note','옛 노트','k1','h')"
        )
        c.execute(
            "insert into memory_pages (account, profile, type, slug, title, summary, current) values ('a','personal','work','p','t','s','c')"
        )
        c.execute("insert into memory_episode_marks (episode_id, outcome, page_id) values (1, 'used', 1)")

    with pytest.raises(LegacyLayoutError):
        migrate(url, "memory")

    out = move_to_schema(url, "memory")
    assert out["tables"] >= 13
    assert not {t for t in _tables(url, "public") if t.startswith("memory_") or t == "alembic_version"}
    assert move_to_schema(url, "memory")["tables"] == out["tables"]  # 다시 실행해도 안전
    assert migrate(url, "memory") == []  # 기록표가 같이 옮겨져 이미 최신

    db = Database(url, schema="memory")
    try:
        with db.raw_tx() as c:
            assert c.execute("select body from memory_episodes where id = 1").fetchone()["body"] == "옛 노트"
            new_id = c.execute(
                "insert into memory_episodes (account, profile, kind, body, idempotency_key, content_hash) "
                "values ('a','personal','note','새 노트','k2','h') returning id"
            ).fetchone()["id"]
            assert new_id == 2  # 시퀀스가 표와 함께 옮겨졌다
        with pytest.raises(psycopg.errors.RaiseException):  # 덧붙이기만 트리거도 같이
            with db.raw_tx() as c:
                c.execute("update memory_episodes set body = 'x' where id = 1")
        with pytest.raises(psycopg.errors.RaiseException):  # 표시 배타 트리거 (함수가 옮겨진 표를 찾는다)
            with db.raw_tx() as c:
                c.execute("insert into memory_episode_marks (episode_id, outcome) values (1, 'held')")
        with pytest.raises(psycopg.errors.CheckViolation):  # 도메인도 옮겨졌다
            with db.raw_tx() as c:
                c.execute(
                    "insert into memory_episodes (account, profile, kind, body, idempotency_key, content_hash) "
                    "values ('a','Bad','note','b','k3','h')"
                )
    finally:
        db.close()


def test_non_superuser_with_preinstalled_extensions(fresh_db):
    """운영 배치: 확장은 슈퍼유저가 public에 먼저, 스키마 memory는 서비스 계정 소유. 서비스 계정으로 migrate."""
    url = fresh_db()
    role, pw = f"fm_role_{uuid.uuid4().hex[:6]}", "role-test-pw"  # allow-secret
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("create extension if not exists vector schema public")
        c.execute("create extension if not exists pg_bigm schema public")
        c.execute(sql.SQL("create role {} login password {}").format(sql.Identifier(role), sql.Literal(pw)))
        c.execute(sql.SQL("create schema memory authorization {}").format(sql.Identifier(role)))
        c.execute("revoke create on schema public from public")
    scheme, rest = url.split("://", 1)
    host_db = rest.split("@", 1)[1]
    role_url = f"{scheme}://{role}:{pw}@{host_db}"
    try:
        assert migrate(role_url, "memory")
        with psycopg.connect(role_url) as c:
            assert c.execute("select rolsuper from pg_roles where rolname = current_user").fetchone() == (False,)
            owner = c.execute("select tableowner from pg_tables where schemaname='memory' and tablename='memory_episodes'").fetchone()
            assert owner == (role,)
    finally:
        with psycopg.connect(url, autocommit=True) as c:
            c.execute(sql.SQL("drop owned by {}").format(sql.Identifier(role)))
            c.execute(sql.SQL("drop role {}").format(sql.Identifier(role)))


def test_trigger_functions_work_without_search_path(database_url, app):
    """트리거 함수는 search_path가 고정돼 있어 psql 기본 연결(public만)에서도 자기 표를 찾는다."""
    from folio_memory_server.ingest import episodes

    eid = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="경로 시험", idempotency_key="sp")[0]
    with psycopg.connect(database_url) as c:  # search_path 기본값
        c.execute("insert into memory.memory_episode_marks (episode_id, outcome) values (%s, 'held')", (eid,))
        c.execute(
            "insert into memory.memory_pages (account, profile, type, slug, title, summary, current) values ('acct','personal','work','sp','t','s','c')"
        )
        with pytest.raises(psycopg.errors.RaiseException):
            c.execute(
                "insert into memory.memory_episode_marks (episode_id, outcome, page_id) "
                "select %s, 'used', id from memory.memory_pages where slug = 'sp'",
                (eid,),
            )


def test_move_needs_a_target_schema(fresh_db):
    url = fresh_db()
    migrate(url, None)
    for bad in (None, ""):
        with pytest.raises(ValueError):
            move_to_schema(url, bad)
    with psycopg.connect(url) as c, pytest.raises(psycopg.errors.RaiseException):  # SQL만 직접 돌려도 목표 없이는 멈춘다
        c.execute(MOVE_SQL.read_text("utf-8"))  # type: ignore[arg-type]
    assert "memory_episodes" in _tables(url, "public")


def test_move_to_custom_schema(fresh_db):
    url = fresh_db()
    migrate(url, None)
    assert move_to_schema(url, "mem_alt")["tables"] >= 13
    assert migrate(url, "mem_alt") == []
    with psycopg.connect(url) as c:
        path = c.execute("select proconfig from pg_proc where proname = 'memory_marks_exclusive'").fetchone()
    assert path == (["search_path=mem_alt, public"],)


def test_tool_column_leaves_old_rows_alone(fresh_db):
    """0014는 이미 있는 원문 줄과 에피소드를 고치지 않고 빈 tool 칸만 더한다."""
    url = fresh_db()
    with psycopg.connect(url) as c:
        ensure_schema(c, "memory")
    command.upgrade(alembic_config(url, "memory"), "0013")

    def rows() -> dict[str, list[dict]]:
        with psycopg.connect(url) as c:
            return {
                t: [r[0] for r in c.execute(sql.SQL("select to_jsonb(t) from memory.{} t order by id").format(sql.Identifier(t)))]
                for t in ("memory_raw_lines", "memory_episodes")
            }

    with psycopg.connect(url) as c:
        c.execute(
            "insert into memory.memory_raw_lines (account, profile, agent, repo, session_id, line_uuid, role, text) "
            "values ('a','personal','claude-code','r','s1','u0','user','옛 줄'), ('a','work',null,null,'s1','u1','assistant','이름 없는 줄')"
        )
        c.execute(
            "insert into memory.memory_episodes (account, profile, agent, kind, origin, body, idempotency_key, content_hash) "
            "values ('a','personal','codex','note','user','옛 노트','k1','h1'), ('a','work',null,'event',null,'이름 없는 노트','k2','h2')"
        )
    before = rows()
    assert all(len(r) == 2 and "tool" not in r[0] for r in before.values())

    assert migrate(url, "memory")

    assert rows() == {t: [{**r, "tool": None} for r in old] for t, old in before.items()}
