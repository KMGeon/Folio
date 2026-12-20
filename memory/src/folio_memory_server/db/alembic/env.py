"""Alembic 환경. 자동 생성은 db/models.py의 메타데이터와 DB를 비교한다.

스키마(cfg.attributes["schema"])가 있으면 search_path=<schema>,public 으로 연결하고 기록표도 그 스키마에 둔다.
마이그레이션은 이름을 스키마 없이 쓴다 → search_path 첫 칸(자기 스키마)에 만들어진다.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import engine_from_config, pool

from folio_memory_server.db.models import Base, compare_type
from folio_memory_server.db.pool import connect_args

config = context.config
target_metadata = Base.metadata
schema = config.attributes.get("schema")

# 마이그레이션 SQL이 맡는 것(도메인·트리거·검사)은 비교에서 뺀다
IGNORED_TABLES = {"schema_migrations", "alembic_version"}


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "table" and name in IGNORED_TABLES)


def run_migrations_online() -> None:
    engine = engine_from_config(
        config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.", poolclass=pool.NullPool, connect_args=connect_args(schema)
    )
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            compare_type=compare_type,
            version_table_schema=schema,
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
