"""스키마 배치(CONTRACTS §1): 자기 스키마 + public 확장, 슈퍼유저 아닌 계정."""

from __future__ import annotations

import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor

import psycopg
import pytest
from alembic import command
from alembic.script import ScriptDirectory
from psycopg import sql
from sqlalchemy.exc import ProgrammingError

from folio_memory_server.cli import main
from folio_memory_server.db import migrate
from folio_memory_server.db.migrate import TablesInPublicError, alembic_config, ensure_schema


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


@pytest.mark.parametrize("schema", ["memory", "mem_alt", None])
def test_new_install_goes_to_its_schema_and_stays(fresh_db, schema):
    """빈 DB에 올리면 표·기록표·함수가 모두 그 스키마에 생기고 (None = MEMORY_DB_SCHEMA=public), 다시 돌려도 자료가 그대로다."""
    url, home = fresh_db(), schema or "public"
    head = ScriptDirectory.from_config(alembic_config(url, schema)).get_current_head()
    assert migrate(url, schema) == [head]
    assert {"memory_episodes", "memory_chunks", "alembic_version"} <= _tables(url, home)
    if schema:
        assert _tables(url, "public") == set()

    def rows(c):
        return c.execute(sql.SQL("select to_jsonb(e) from {}.memory_episodes e order by id").format(sql.Identifier(home))).fetchall()

    with psycopg.connect(url) as c:  # search_path 기본값: 트리거 함수가 자기 스키마를 스스로 찾는다
        c.execute(
            sql.SQL(
                "insert into {}.memory_episodes (account, profile, kind, body, idempotency_key, content_hash) "
                "values ('a','personal','note','먼저 있던 노트','k1','h')"
            ).format(sql.Identifier(home))
        )
        before = rows(c)
    assert migrate(url, schema) == []
    with psycopg.connect(url) as c:
        assert rows(c) == before and len(before) == 1
        with pytest.raises(psycopg.errors.RaiseException):  # 덧붙이기만 하는 규칙도 그 스키마에 있다
            c.execute(sql.SQL("update {}.memory_episodes set body = 'x'").format(sql.Identifier(home)))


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


def test_list_order_column_leaves_old_pages_alone(fresh_db):
    """0033은 있던 페이지를 그대로 두고 listed_at만 더한다 (지난 페이지는 고친 때). 그 뒤로는 목록의 줄이 바뀔 때만 DB가 고친다."""
    url = fresh_db()
    with psycopg.connect(url) as c:
        ensure_schema(c, "memory")
    cfg = alembic_config(url, "memory")
    command.upgrade(cfg, "0032")
    with psycopg.connect(url) as c:
        c.execute(
            "insert into memory.memory_pages (account, profile, type, slug, title, summary, current, updated_at) "
            "values ('a','personal','work','old','t','s','c', now() - interval '3 days')"
        )

    def moved() -> bool:
        with psycopg.connect(url) as c:  # search_path 기본값: 트리거 함수는 여기서도 돈다
            return c.execute("select listed_at > updated_at from memory.memory_pages").fetchone()[0]

    def change(column: str) -> None:
        with psycopg.connect(url) as c:
            c.execute(sql.SQL("update memory.memory_pages set {} = {} || '2'").format(sql.Identifier(column), sql.Identifier(column)))

    assert "0033" in migrate(url, "memory") and not moved()
    change("current")  # 본문만 고치면 제자리
    assert not moved()
    change("summary")
    assert moved()
    command.downgrade(cfg, "0032")
    assert "0033" in migrate(url, "memory")
    with psycopg.connect(url) as c:
        assert c.execute("select slug, summary, current from memory.memory_pages").fetchall() == [("old", "s2", "c2")]


def _version(url: str) -> str:
    with psycopg.connect(url) as c:
        return c.execute("select version_num from memory.alembic_version").fetchone()[0]


def _at(url: str, revision: str) -> None:
    """기억 하나가 든, 그 판에 머문 DB."""
    with psycopg.connect(url) as c:
        ensure_schema(c, "memory")
    command.upgrade(alembic_config(url, "memory"), revision)
    with psycopg.connect(url) as c:
        c.execute(
            "insert into memory.memory_episodes (account, profile, kind, body, idempotency_key, content_hash) "
            "values ('a','personal','note','먼저 있던 노트','k1','h')"
        )


def _notes(url: str, schema: str = "memory") -> list[str]:
    with psycopg.connect(url) as c:
        return [r[0] for r in c.execute(sql.SQL("select body from {}.memory_episodes").format(sql.Identifier(schema)))]


def _wait_until_blocked(c: psycopg.Connection, migration: Future) -> None:
    """마이그레이션이 다른 트랜잭션의 표 잠금을 기다리기 시작할 때까지 기다린다."""
    for _ in range(600):
        waiting = c.execute(
            "select 1 from pg_locks where not granted and locktype = 'relation' and database = "
            "(select oid from pg_database where datname = current_database())"
        ).fetchone()
        if waiting:
            return
        assert not migration.done(), migration.result()  # 기다리지 않고 끝났으면 겹친 것이 아니다
        time.sleep(0.05)
    raise AssertionError("마이그레이션이 잠금을 기다리지 않는다")


@pytest.mark.parametrize("start", ["0013", "0014"])
@pytest.mark.parametrize("work", ["dream", "read", "finish"])
def test_migration_does_not_deadlock_with_a_running_worker(fresh_db, start, work):
    """옛 작업자가 페이지를 쥔 채(드림은 고치고, 요청은 읽고) 이어서 표시를 만져도 둘 다 끝난다.
    드림을 끝내는 작업자가 다음 작업을 걸고(작업 표) 이어서 실행을 닫아도(실행 표) 그렇다.

    마이그레이션이 정말 기다리기 시작한 것을 보고 나서 다음 문장을 보내므로, 빠르기에 기대지 않는다."""
    url = fresh_db()
    _at(url, start)
    with psycopg.connect(url) as c:
        c.execute(
            "insert into memory.memory_pages (account, profile, type, slug, title, summary, current) values ('a','personal','work','p','t','s','c')"
        )
    first, then = {
        "dream": (
            "update memory_pages set version = version + 1",
            "insert into memory_episode_marks (episode_id, outcome, page_id, page_version) select e.id, 'used', p.id, 2 from memory_episodes e, memory_pages p",
        ),
        "read": ("select id from memory_pages", "select episode_id from memory_episode_marks"),
        "finish": ("insert into memory_jobs (account, kind) values ('a', 'dream')", "update memory_runs set status = status"),
    }[work]
    with ThreadPoolExecutor(1) as pool, psycopg.connect(url, autocommit=True) as watch:
        with psycopg.connect(url, options="-c search_path=memory,public") as worker:
            worker.execute(first)
            migration = pool.submit(migrate, url, "memory")
            _wait_until_blocked(watch, migration)
            worker.execute(then)
        assert migration.result(timeout=60) == [ScriptDirectory.from_config(alembic_config(url, "memory")).get_current_head()]
    with psycopg.connect(url) as c:
        marks = c.execute("select count(*) from memory.memory_episode_marks").fetchone()[0]
    assert marks == (1 if work == "dream" else 0)


@pytest.mark.parametrize("released", ["0011", "0013"])  # 0.14.0과 0.15.0이 머문 자리
def test_upgrade_from_a_released_version(fresh_db, released):
    url = fresh_db()
    _at(url, released)
    head = ScriptDirectory.from_config(alembic_config(url, "memory")).get_current_head()
    assert migrate(url, "memory") == [head]
    assert _version(url) == head and _notes(url) == ["먼저 있던 노트"]


def test_each_migration_is_committed_on_its_own(fresh_db):
    """뒤의 것이 실패해도 앞의 것은 적용된 채 남고, 까닭을 없애고 다시 돌리면 이어서 끝까지 간다."""
    url = fresh_db()
    _at(url, "0013")
    rule = "alter table memory.memory_pages {} constraint memory_pages_owner_private"
    with psycopg.connect(url) as c:
        c.execute(rule.format("drop"))  # 0016이 바꿀 규칙이 없어 거기서 실패한다
    with pytest.raises(ProgrammingError, match="memory_pages_owner_private"):
        migrate(url, "memory")
    assert _version(url) == "0015"
    with psycopg.connect(url) as c:
        assert c.execute("select tool from memory.memory_episodes").fetchone() == (None,)  # 0014의 칸이 남아 있다
        c.execute(rule.format("add") + " check (true)")
    assert migrate(url, "memory") == [ScriptDirectory.from_config(alembic_config(url, "memory")).get_current_head()]
    assert _notes(url) == ["먼저 있던 노트"]


def test_tables_in_public_stop_the_migration(fresh_db, monkeypatch, capsys):
    """public의 기억을 두고 빈 스키마로 뜨지 않는다. MEMORY_DB_SCHEMA=public이면 그대로 올라간다."""
    url = fresh_db()
    command.upgrade(alembic_config(url, None), "0013")
    with psycopg.connect(url) as c:
        c.execute(
            "insert into memory_episodes (account, profile, kind, body, idempotency_key, content_hash) "
            "values ('a','personal','note','public의 노트','k1','h')"
        )
    with pytest.raises(TablesInPublicError):
        migrate(url, "memory")
    monkeypatch.setenv("MEMORY_DATABASE_URL", url)
    monkeypatch.setenv("MEMORY_DEFAULT_ACCOUNT", "a")
    monkeypatch.setenv("MEMORY_DB_SCHEMA", "memory")
    assert main(["migrate"]) == 1
    assert "MEMORY_DB_SCHEMA=public" in capsys.readouterr().err
    with psycopg.connect(url) as c:  # 멈추기 전에 아무것도 만들지 않는다
        assert c.execute("select 1 from pg_namespace where nspname = 'memory'").fetchone() is None
    monkeypatch.setenv("MEMORY_DB_SCHEMA", "public")
    assert main(["migrate"]) == 0
    assert _notes(url, "public") == ["public의 노트"]
    assert migrate(url, None) == []
