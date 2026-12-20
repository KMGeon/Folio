"""모델(db/models.py)과 실제 DB(마이그레이션 결과)가 같은지. 어긋나면 마이그레이션을 만들라는 뜻이다."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from folio_memory_server.db.models import Base, compare_type


def test_models_match_db(app):
    with app.db.engine.connect() as conn:
        ctx = MigrationContext.configure(
            conn,
            opts={
                "compare_type": compare_type,
                "include_object": lambda o, n, t, r, c: not (t == "table" and n in ("alembic_version", "schema_migrations")),
            },
        )
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], "\n".join(map(str, diff))


def test_typed_query_compiles():
    from sqlalchemy import select
    from sqlalchemy.dialects import postgresql

    from folio_memory_server.db.models import Chunk

    sql = str(select(Chunk.id).order_by(Chunk.embedding.cosine_distance([0.0] * 3)).compile(dialect=postgresql.dialect()))
    assert "<=>" in sql
