"""DB 구조 적용: Alembic upgrade head. 서버·작업자가 같이 떠도 advisory lock으로 한 번만.

- schema가 있으면(기본 "memory") 연결은 search_path=<schema>,public, Alembic 기록표도 그 스키마에 둔다.
- 밀린 마이그레이션은 하나씩 커밋한다 (alembic/env.py).
- public에 memory의 표가 있는데 schema에는 없으면 멈춘다: 빈 DB로 뜨면 기억이 사라진 것처럼 보인다.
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


class TablesInPublicError(RuntimeError):
    """public에 memory의 표가 있는데 목표 스키마는 비어 있다."""

    def __init__(self, schema: str):
        super().__init__(
            f"기억이 든 표가 스키마 public에 있는데 MEMORY_DB_SCHEMA는 {schema}입니다. 이대로 올리면 빈 DB로 시작하므로 멈췄습니다. "
            "public의 표를 계속 쓰려면 memory의 환경 변수에 MEMORY_DB_SCHEMA=public을 넣고 다시 실행해 주세요"
        )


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
                    raise TablesInPublicError(schema)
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
