"""Alembic 환경. 자동 생성은 db/models.py의 메타데이터와 DB를 비교한다.

스키마(cfg.attributes["schema"])가 있으면 search_path=<schema>,public 으로 연결하고 기록표도 그 스키마에 둔다.
마이그레이션은 이름을 스키마 없이 쓴다 → search_path 첫 칸(자기 스키마)에 만들어진다.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.schema import SchemaItem

from folio_memory_server.db.models import Base, compare_type
from folio_memory_server.db.pool import connect_args

config = context.config
target_metadata = Base.metadata
schema = config.attributes.get("schema")

# 마이그레이션 SQL이 맡는 것(도메인·트리거·검사)은 비교에서 뺀다
IGNORED_TABLES = {"alembic_version"}


def include_object(obj: SchemaItem, name: str | None, type_: str, reflected: bool, compare_to: SchemaItem | None):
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
            # 마이그레이션마다 따로 커밋한다. 하나로 묶으면 밀린 것들이 잠근 표를 끝까지 쥐고 있어,
            # 배포 중에 도는 드림(페이지 → 노트 순서로 잠근다)과 서로 기다리다 한쪽이 실패한다(교착).
            # 도중에 실패하면 앞의 것은 적용된 채 남고, 다시 돌리면 이어서 올린다.
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
