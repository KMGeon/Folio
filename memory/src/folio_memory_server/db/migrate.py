"""DB 구조 적용: Alembic upgrade head. 서버·작업자가 같이 떠도 advisory lock으로 한 번만.

- schema가 있으면(기본 "memory") 연결은 search_path=<schema>,public, Alembic 기록표도 그 스키마에 둔다.
- 예전 방식(schema_migrations 표)으로 0001을 적용한 DB는 Alembic 0001로 표시(stamp)만 하고 이어 간다.
- public에 예전 memory_* 표가 남아 있고 스키마는 비었으면 멈춘다 → `folio-memory-server move-to-schema` 먼저.
"""

from __future__ import annotations

import pathlib

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql

from .pool import connect_args, sqlalchemy_url

ALEMBIC_DIR = pathlib.Path(__file__).parent / "alembic"
MOVE_SQL = pathlib.Path(__file__).parent / "move_to_schema.sql"
LOCK_ID = 727201


class LegacyLayoutError(RuntimeError):
    """public에 예전 표가 남아 있다."""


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
                if _exists(conn, "public.memory_episodes") and not _exists(conn, f"{schema}.memory_episodes"):
                    raise LegacyLayoutError(
                        f"memory tables are still in public; run `folio-memory-server move-to-schema` (→ {schema}) first"
                    )
                ensure_schema(conn, schema)
            version_table = f"{target}.alembic_version"
            has_alembic = _exists(conn, version_table)
            legacy = _exists(conn, f"{target}.schema_migrations")
            before = _version(conn, target) if has_alembic else None
            if not has_alembic and legacy:
                command.stamp(cfg, "0001")
                before = "0001"
            command.upgrade(cfg, "head")
            after = _version(conn, target)
        finally:
            conn.execute("select pg_advisory_unlock(%s)", (LOCK_ID,))
    return [] if before == after or after is None else [after]


def _version(conn: psycopg.Connection, schema: str) -> str | None:
    row = conn.execute(sql.SQL("select version_num from {}.alembic_version").format(sql.Identifier(schema))).fetchone()
    return row[0] if row else None


def move_to_schema(url: str, schema: str | None) -> dict:
    """예전 배치(public.memory_*)를 schema로 옮긴다. 한 트랜잭션, 다시 실행해도 안전."""
    if not schema:
        raise ValueError("move-to-schema needs a target schema (MEMORY_DB_SCHEMA other than public)")
    with psycopg.connect(url) as conn:
        conn.execute("select set_config('folio.target_schema', %s, true)", (schema,))
        conn.execute(MOVE_SQL.read_text("utf-8"))  # type: ignore[arg-type]
        moved = conn.execute(
            "select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = %s and c.relkind = 'r'",
            (schema,),
        ).fetchone()
    return {"schema": schema, "tables": moved[0] if moved else 0}
