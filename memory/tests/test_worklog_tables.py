"""한 일의 표와 마이그레이션(0025~0028): 규칙, 원문 보존, 잠금, 색인."""

from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

import psycopg
import pytest
import test_db_schema
from alembic import command
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, select, text
from sqlalchemy.dialects import postgresql

from folio_memory_server.db import migrate
from folio_memory_server.db.migrate import alembic_config, ensure_schema
from folio_memory_server.db.models import RawLine, Worklog, WorklogSince
from folio_memory_server.db.pool import connect_args, sqlalchemy_url
from folio_memory_server.worklog import clock, lines

fresh_db = test_db_schema.fresh_db

DAY = date(2026, 12, 30)
ROW = "insert into memory_worklogs (account, profile, span, day) values (%s, %s, %s, %s)"


def _refused(app, error: type[psycopg.Error], query: str, values: tuple = ()) -> None:
    with pytest.raises(error):
        with app.db.raw_tx() as conn:
            conn.execute(query, values)


def test_one_row_per_day_and_profile(app):
    with app.db.raw_tx() as conn:
        for row in (
            ("acct", "personal", "day", DAY),
            ("acct", "work", "day", DAY),
            ("acct", "personal", "week", DAY),
            ("b", "personal", "day", DAY),
        ):
            conn.execute(ROW, row)
        made = conn.execute("select read, pieces, body, stale, model, generated_at from memory_worklogs where account = 'b'").fetchone()
    assert made == {"read": {}, "pieces": [], "body": None, "stale": True, "model": None, "generated_at": None}
    _refused(app, psycopg.errors.UniqueViolation, ROW, ("acct", "personal", "day", DAY))
    _refused(app, psycopg.errors.CheckViolation, ROW, ("acct", "personal", "month", DAY))
    _refused(app, psycopg.errors.CheckViolation, ROW, ("acct", "Bad Profile", "day", DAY))
    _refused(app, psycopg.errors.NotNullViolation, ROW, ("acct", None, "day", DAY))


def test_emptied_body_is_null_in_the_db(app):
    """비운 정리는 JSON의 null이 아니라 빈 칸이다. 그래야 '아직 만들지 않음'을 is null 하나로 찾는다."""
    with app.db.tx() as s:
        s.add(Worklog(account="acct", profile="personal", span="day", day=DAY, body={"summary": "한 줄", "entries": []}))
    with app.db.tx() as s:
        row = s.scalars(select(Worklog).where(Worklog.body.is_not(None))).one()
        row.body = None
    with app.db.tx() as s:
        assert s.scalars(select(Worklog).where(Worklog.body.is_(None))).one().day == DAY


def test_start_is_kept_in_one_row(app):
    with app.db.tx() as s:
        assert s.scalars(select(WorklogSince.id)).all() == [1]
    _refused(app, psycopg.errors.CheckViolation, "insert into memory_worklog_since (id) values (2)")
    _refused(app, psycopg.errors.UniqueViolation, "insert into memory_worklog_since default values")


def test_worklog_is_a_job_kind_and_a_usage_purpose(app):
    """새 이름이 들어가고, 전부터 쓰던 이름도 모두 그대로 들어간다."""
    job = "insert into memory_jobs (account, kind) values ('acct', %s)"
    usage = "insert into memory_usage (account, provider, model, purpose) values ('acct', 'fake', 'm', %s)"
    with app.db.raw_tx() as conn:
        for kind in ("extract", "dream", "reindex", "redact", "purge", "switch_index", "review", "worklog"):
            conn.execute(job, (kind,))
        for purpose in ("extract", "dream", "embed", "recall_embed", "rerank", "standup", "check", "answer", "worklog"):
            conn.execute(usage, (purpose,))
    _refused(app, psycopg.errors.CheckViolation, job, ("diary",))
    _refused(app, psycopg.errors.CheckViolation, usage, ("diary",))


def test_raw_lines_survive_going_up_down_and_up(fresh_db):
    url = fresh_db()
    with psycopg.connect(url) as c:
        ensure_schema(c, "memory")
    cfg = alembic_config(url, "memory")
    command.upgrade(cfg, "0024")
    with psycopg.connect(url, **connect_args("memory")) as c:
        c.execute(
            "insert into memory_raw_lines (account, profile, agent, tool, repo, session_id, line_uuid, role, text, ts) values "
            "('a','personal','laptop','claude-code','folio','s1','u0','user','시각이 있는 줄','2026-12-30 03:59+09'), "
            "('a','work',null,null,null,'s1','u1','assistant','시각이 없는 줄',null)"
        )
        c.execute("insert into memory_jobs (account, kind) values ('a','extract')")
        c.execute(
            "insert into memory_usage (account, provider, model, purpose) values ('a','fake','m','extract'), ('a','fake','m','answer')"
        )

    def lines() -> list[dict]:
        with psycopg.connect(url, **connect_args("memory")) as c:
            return [r[0] for r in c.execute("select to_jsonb(l) from memory_raw_lines l order by id")]

    def names(query: str) -> list[str]:
        with psycopg.connect(url, **connect_args("memory")) as c:
            return [r[0] for r in c.execute(query)]

    before = lines()
    assert len(before) == 2

    assert migrate(url, "memory") == [ScriptDirectory.from_config(cfg).get_current_head()]
    assert lines() == before
    assert names("select 'on' from memory_worklog_since where since between now() - interval '1 minute' and now()") == ["on"]
    with psycopg.connect(url, **connect_args("memory")) as c:
        c.execute(ROW, ("a", "personal", "day", DAY))
        c.execute("insert into memory_jobs (account, kind) values ('a','worklog')")
        c.execute("insert into memory_usage (account, provider, model, purpose) values ('a','fake','m','worklog')")

    command.downgrade(cfg, "0024")
    assert lines() == before
    new = "relname like 'memory_worklog%' or relname in ('memory_raw_lines_when', 'memory_raw_lines_first_said')"
    assert names(f"select relname::text from pg_class where {new}") == []
    assert names("select kind from memory_jobs") == ["extract"]
    assert names("select purpose from memory_usage order by id") == ["extract", "answer"]

    assert migrate(url, "memory")
    assert lines() == before
    assert names("select kind from memory_jobs") == ["extract"]
    assert names("select purpose from memory_usage order by id") == ["extract", "answer"]


def test_each_step_locks_one_old_table(fresh_db):
    """전부터 있던 표를 둘 이상 잠그면 배포 중에 도는 작업자와 서로 기다리다 멈춘다 (0017의 설명)."""
    url = fresh_db()
    with psycopg.connect(url) as c:
        ensure_schema(c, "memory")
    cfg = alembic_config(url, "memory")
    command.upgrade(cfg, "0024")
    scripts = ScriptDirectory.from_config(cfg)
    tables = "select tablename::text from pg_tables where schemaname = 'memory'"
    blocking = (
        "select distinct c.relname::text from pg_locks l join pg_class c on c.oid = l.relation where l.pid = pg_backend_pid() and l.granted "
        "and l.mode in ('ShareLock','ShareRowExclusiveLock','ExclusiveLock','AccessExclusiveLock')"
    )
    engine = create_engine(sqlalchemy_url(url), connect_args=connect_args("memory"))
    locked: dict[str, set[str]] = {}
    try:
        for step in ("0025", "0026", "0027", "0028"):
            with engine.begin() as conn:
                old = set(conn.scalars(text(tables)))
                with Operations.context(MigrationContext.configure(conn)):
                    scripts.get_revision(step).module.upgrade()
                locked[step] = old & set(conn.scalars(text(blocking)))
    finally:
        engine.dispose()
    assert locked == {"0025": set(), "0026": {"memory_jobs"}, "0027": {"memory_usage"}, "0028": {"memory_raw_lines"}}


def _plan(app, query) -> str:
    sql = query.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    with app.db.raw_tx() as conn:
        conn.execute("set local enable_seqscan = off")
        return "\n".join(r["QUERY PLAN"] for r in conn.execute(f"explain {sql}"))


def test_day_query_uses_the_index(app):
    start, end = clock.day_range(DAY, ZoneInfo("Asia/Seoul"))
    when = clock.line_when()
    plan = _plan(app, select(RawLine.id).where(when >= start, when < end))
    assert "memory_raw_lines_when" in plan, plan


def test_first_words_of_a_talk_use_the_index(app):
    """몇 달 이어진 대화에서도 첫 사용자 줄 하나만 읽는다. 이 색인이 없으면 날마다 그 대화의 사용자 줄을 다 읽는다."""
    talks = lines._talks(*clock.day_range(DAY, ZoneInfo("Asia/Seoul")), "Asia/Seoul")
    plan = _plan(app, select(talks.c.session_id).where(talks.c.account == "acct", lines._of_person(talks)))
    assert "memory_raw_lines_first_said" in plan, plan
