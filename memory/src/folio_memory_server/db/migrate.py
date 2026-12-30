"""DB 구조 적용: Alembic upgrade head. 서버·작업자가 같이 떠도 advisory lock으로 한 번만.

- schema가 있으면(기본 "memory") 연결은 search_path=<schema>,public, Alembic 기록표도 그 스키마에 둔다.
- schema가 없으면(MEMORY_DB_SCHEMA=public) 표와 기록표를 public에 둔다.
"""

from __future__ import annotations

import pathlib

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql

from .pool import connect_args, sqlalchemy_url

ALEMBIC_DIR = pathlib.Path(__file__).parent / "alembic"
LOCK_ID = 727201


def alembic_config(url: str, schema: str | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(ALEMBIC_DIR))
    cfg.set_main_option("sqlalchemy.url", sqlalchemy_url(url).replace("%", "%%"))
    cfg.attributes["schema"] = schema
    return cfg


def _exists(conn: psycopg.Connection, qualified: str) -> bool:
    row = conn.execute("select to_regclass(%s) is not null", (qualified,)).fetchone()
    return bool(row and row[0])


def ensure_schema(conn: psycopg.Connection, schema: str) -> None:
    """스키마가 없을 때만 만든다 (있으면 CREATE 권한 없는 계정도 통과)."""
    if conn.execute("select 1 from pg_namespace where nspname = %s", (schema,)).fetchone() is None:
        conn.execute(sql.SQL("create schema {}").format(sql.Identifier(schema)))


def migrate(url: str, schema: str | None = None) -> list[str]:
    cfg = alembic_config(url, schema)
    target = schema or "public"
    with psycopg.connect(url, autocommit=True, **connect_args(schema)) as conn:
        conn.execute("select pg_advisory_lock(%s)", (LOCK_ID,))
        try:
            if schema:
                ensure_schema(conn, schema)
            before = _version(conn, target) if _exists(conn, f"{target}.alembic_version") else None
            command.upgrade(cfg, "head")
            after = _version(conn, target)
        finally:
            conn.execute("select pg_advisory_unlock(%s)", (LOCK_ID,))
    return [] if before == after or after is None else [after]


def _version(conn: psycopg.Connection, schema: str) -> str | None:
    row = conn.execute(sql.SQL("select version_num from {}.alembic_version").format(sql.Identifier(schema))).fetchone()
    return row[0] if row else None
