"""AI 회사·모델·키 설정, 검색용 모델을 바꿀 때 쓰는 새 벡터 칸

- memory_ai_settings: 설치에 한 줄. 비어 있는 칸은 환경 변수 값을 쓴다. version이 바뀌면 API·작업자가 모델을 갈아 끼운다.
- memory_ai_keys: 회사마다 암호화한 키 한 줄 (열쇠는 MEMORY_SECRET_KEY, DB에 없음).
- memory_chunks.embedding_next · embed_model_next: 새 모델의 벡터를 채우는 동안 옛 색인으로 검색을 계속한다.
추가만 하는 변경이라 옛 코드가 그대로 돈다.

Revision ID: 0007
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

PROVIDERS = "'openai','anthropic','gemini','voyage'"
PURPOSES = "'extract','dream','embed','recall_embed','rerank','standup'"
KINDS = "'extract','dream','reindex','redact','purge'"


def _check(table: str, column: str, values: str) -> None:
    name = f"{table}_{column}_check"
    op.execute(f"alter table {table} drop constraint {name}")
    op.execute(f"alter table {table} add constraint {name} check ({column} in ({values}))")


def upgrade() -> None:
    # 드림이 쓰는 순서(페이지 → 조각)대로 미리 잠근다. 배포 중에 옛 작업자가 돌고 있어도 서로 물고 기다리지 않는다
    op.execute("lock table memory_pages, memory_chunks in access exclusive mode")
    op.execute(
        f"""
        create table memory_ai_settings (
          id                  smallint primary key default 1 check (id = 1),
          llm_provider        text check (llm_provider in ({PROVIDERS})),
          extract_model       text,
          dream_model         text,
          embed_provider      text check (embed_provider in ({PROVIDERS})),
          embed_model         text,
          next_embed_provider text check (next_embed_provider in ({PROVIDERS})),
          next_embed_model    text,
          version             bigint not null default 1,
          check (llm_provider is null or (extract_model is not null and dream_model is not null)),
          check ((embed_provider is null) = (embed_model is null)),
          check ((next_embed_provider is null) = (next_embed_model is null))
        );
        insert into memory_ai_settings (id) values (1);
        create table memory_ai_keys (
          provider   text primary key check (provider in ({PROVIDERS})),
          sealed     text not null check (sealed like 'v1:%%'),
          hint       text not null check (char_length(hint) <= 4),
          updated_at timestamptz not null default now()
        );
        alter table memory_chunks
          add column embedding_next vector(1024),
          add column embed_model_next text;
        """.replace("%%", "%")
    )
    _check("memory_usage", "provider", PROVIDERS + ",'fake'")
    _check("memory_usage", "purpose", PURPOSES + ",'check'")
    _check("memory_jobs", "kind", KINDS + ",'switch_index'")


def downgrade() -> None:
    op.execute("delete from memory_usage where purpose = 'check' or provider in ('openai','gemini')")
    op.execute("delete from memory_jobs where kind = 'switch_index'")
    _check("memory_usage", "provider", "'anthropic','voyage','fake'")
    _check("memory_usage", "purpose", PURPOSES)
    _check("memory_jobs", "kind", KINDS)
    op.execute("alter table memory_chunks drop column embedding_next, drop column embed_model_next")
    op.execute("drop table memory_ai_keys")
    op.execute("drop table memory_ai_settings")
