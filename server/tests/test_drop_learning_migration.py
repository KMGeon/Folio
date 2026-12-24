"""alembic 0005: 배움(책·원칙)을 지운다. 책·원칙 글과 그 둘만 쓰던 칸이 사라지고, 나머지 글은 남는다 (real DB)."""

import json
import uuid

import psycopg
from alembic import command
from psycopg.conninfo import conninfo_to_dict

from folio_server.db.migrate import alembic_config, current_revision, head_revision, migrate

BOOK_COLUMNS = ("author", "reading_status", "finished_on", "source_id", "source_note")


def _columns(url: str) -> set[str]:
    with psycopg.connect(url, autocommit=True) as conn:
        rows = conn.execute(
            "select column_name from information_schema.columns where table_schema = 'app' and table_name = 'library_docs'"
        ).fetchall()
    return {r[0] for r in rows}


def test_migration_0005_drops_books_and_principles(database_url):
    db = f"learn_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(f"create database {db}")
    try:
        p = conninfo_to_dict(database_url)
        url = f"postgresql://{p['user']}:{p['password']}@{p['host']}:{p['port']}/{db}"  # allow-secret
        command.upgrade(alembic_config(url), "0004")
        files = json.dumps([{"name": "본문", "body": "x"}])
        with psycopg.connect(url, autocommit=True) as conn:
            acc = conn.execute("insert into app.accounts (handle, memory_account) values ('learner', 'learner') returning id").fetchone()[0]
            book = conn.execute(
                "insert into app.library_docs (account_id, title, kind, files, reading_status) values (%s, '책', 'book', %s, 'done') returning id",
                (acc, files),
            ).fetchone()[0]
            conn.execute(
                "insert into app.library_docs (account_id, title, kind, files, source_id) values (%s, '원칙', 'principle', %s, %s)",
                (acc, files, book),
            )
            conn.execute("insert into app.library_docs (account_id, title, kind, files) values (%s, '스킬', 'skill', %s)", (acc, files))

        migrate(url)
        assert current_revision(url) == head_revision()
        with psycopg.connect(url, autocommit=True) as conn:
            assert conn.execute("select kind from app.library_docs").fetchall() == [("skill",)]
            try:
                conn.execute("insert into app.library_docs (account_id, title, kind, files) values (%s, 'x', 'book', %s)", (acc, files))
                raise AssertionError("a book was still accepted")
            except psycopg.errors.CheckViolation:
                pass
        assert not _columns(url) & set(BOOK_COLUMNS)

        command.downgrade(alembic_config(url), "0004")
        assert set(BOOK_COLUMNS) <= _columns(url)
        migrate(url)
        assert current_revision(url) == head_revision() and not _columns(url) & set(BOOK_COLUMNS)
    finally:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute(f"drop database if exists {db} with (force)")
