"""db/models.py and the migration SQL describe the same tables."""

import uuid

import psycopg
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from sqlalchemy import create_engine

from folio_server.db.engine import sqlalchemy_url
from folio_server.db.migrate import current_revision, head_revision, migrate
from folio_server.db.models import SCHEMA, Base

# 없앤 기능(서재, mem0 호환 경로)의 표: 이미 돌고 있는 서버의 자료를 지우지 않는다. 읽는 코드는 없다.
LEFT_BEHIND = {"library_docs", "mem0_events", "mem0_compat_calls"}


def _ignore(obj, name, type_, reflected, compare_to):
    # Indexes and checks live in the SQL only (expression and partial indexes the models do not carry).
    return type_ not in ("index", "unique_constraint", "foreign_key_constraint") and name not in {"alembic_version", *LEFT_BEHIND}


def test_models_match_db(database_url):
    # Default search_path here: with app first, reflection would see the tables under no schema name.
    engine = create_engine(sqlalchemy_url(database_url))
    try:
        with engine.connect() as conn:
            ctx = MigrationContext.configure(
                conn,
                opts={"include_schemas": True, "include_object": _ignore, "include_name": lambda n, t, p: t != "schema" or n == SCHEMA},
            )
            diff = compare_metadata(ctx, Base.metadata)
    finally:
        engine.dispose()
    assert diff == []


def test_alembic_keeps_its_record_in_schema_app(sql):
    assert sql.execute("select version_num from app.alembic_version").fetchone()[0] == head_revision()
    assert sql.execute("select to_regclass('public.alembic_version')").fetchone()[0] is None


def test_migrate_as_owner_of_a_schema_the_deploy_already_made(database_url):
    """운영 배치 그대로: 배포(selfhost/db/init.sh)가 schema app 을 folio_server 소유로 미리 만들고,
    folio_server 는 DB 에 스키마를 만들 권한이 없다. 이때도 migrate 가 끝까지 적용되어야 한다."""
    db, role = f"prodlike_{uuid.uuid4().hex[:8]}", f"srv_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(f"create database {db}")
        admin.execute(f"create role {role} login password 'pw'")  # allow-secret
    try:
        params = conninfo_to_dict(database_url)
        with psycopg.connect(make_conninfo(**{**params, "dbname": db}), autocommit=True) as conn:
            conn.execute(f"create schema app authorization {role}")
            conn.execute("revoke create on schema public from public")
            conn.execute(f"revoke all on database {db} from public")
            conn.execute(f"grant connect on database {db} to {role}")
        url = f"postgresql://{role}:pw@{params['host']}:{params['port']}/{db}"  # allow-secret
        migrate(url)
        assert current_revision(url) == head_revision()
        migrate(url)  # 다시 해도 그대로
        assert current_revision(url) == head_revision()
    finally:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute(f"drop database if exists {db} with (force)")
            admin.execute(f"drop role if exists {role}")
