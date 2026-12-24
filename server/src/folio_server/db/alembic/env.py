"""Alembic 환경. 기록표(alembic_version)는 schema app 에 둔다 (CONTRACTS 1장)."""

from __future__ import annotations

from alembic import context
from sqlalchemy import engine_from_config, pool, text

from folio_server.db.models import SCHEMA, Base

config = context.config
target_metadata = Base.metadata


def include_name(name, type_, parent_names):
    if type_ == "schema":
        return name == SCHEMA
    return True


def run_migrations_online() -> None:
    engine = engine_from_config(config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.", poolclass=pool.NullPool)
    with engine.connect() as connection:
        # 배포에서는 selfhost/db/init.sh 이 schema 를 만들어 folio_server 에게 준다. 없을 때만 만든다
        # (CREATE SCHEMA IF NOT EXISTS 도 DB의 CREATE 권한을 먼저 확인하므로 쓰지 않는다).
        if connection.scalar(text("select to_regnamespace(:s) is null"), {"s": SCHEMA}):
            connection.execute(text(f"create schema {SCHEMA}"))
        # 위 확인 쿼리가 연 트랜잭션을 여기서 끝낸다. 열린 채로 두면 begin_transaction() 이 그 안에 들어가
        # 커밋하지 않고, 연결을 닫을 때 마이그레이션 전체가 되돌려진다 (스키마가 이미 있는 운영 배치).
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table_schema=SCHEMA,
            include_schemas=True,
            include_name=include_name,
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
