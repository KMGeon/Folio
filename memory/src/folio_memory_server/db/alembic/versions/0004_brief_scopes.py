"""브리프를 받는 쪽으로 나눈다: USER·MEMORY → scope (shared = 모든 에이전트, 그 밖 = 에이전트 이름)

- memory_briefs.kind → scope. 새 값은 'shared' 또는 에이전트 이름(소문자·숫자·하이픈)
- 예전 USER·MEMORY 행은 기록으로 남기고(새로 쓰지는 못함), 계정마다 마지막 판을 합쳐 shared 1판을 만든다
- 한 칸 6,000자 (예전: USER+MEMORY 합계 4,000자)

Revision ID: 0004
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

SCOPE = "memory_briefs_scope_check"
BODY = "memory_briefs_body_check"


def upgrade() -> None:
    op.execute("alter table memory_briefs drop constraint if exists memory_briefs_kind_check")
    op.execute(f"alter table memory_briefs drop constraint if exists {BODY}")
    op.alter_column("memory_briefs", "kind", new_column_name="scope")
    op.execute(
        "alter table memory_briefs rename constraint memory_briefs_account_kind_version_key to memory_briefs_account_scope_version_key"
    )
    op.create_check_constraint(SCOPE, "memory_briefs", "scope in ('USER','MEMORY') or scope ~ '^[a-z0-9][a-z0-9-]{0,39}$'")
    op.create_check_constraint(BODY, "memory_briefs", "char_length(body) <= 6000")
    op.execute(
        """
        insert into memory_briefs (account, scope, body, version)
        select account,
               'shared',
               concat_ws(E'\\n\\n',
                         case when coalesce(btrim(max(body) filter (where scope = 'USER')), '') <> ''
                              then E'## 나에 대해\\n' || btrim(max(body) filter (where scope = 'USER')) end,
                         case when coalesce(btrim(max(body) filter (where scope = 'MEMORY')), '') <> ''
                              then E'## 기억할 것\\n' || btrim(max(body) filter (where scope = 'MEMORY')) end),
               1
        from (
          select distinct on (account, scope) account, scope, body
          from memory_briefs
          where scope in ('USER', 'MEMORY')
          order by account, scope, version desc
        ) latest
        group by account
        having bool_or(btrim(body) <> '')
        """
    )


def downgrade() -> None:
    op.execute("delete from memory_briefs where scope not in ('USER', 'MEMORY')")
    op.drop_constraint(SCOPE, "memory_briefs", type_="check")
    op.drop_constraint(BODY, "memory_briefs", type_="check")
    op.alter_column("memory_briefs", "scope", new_column_name="kind")
    op.execute(
        "alter table memory_briefs rename constraint memory_briefs_account_scope_version_key to memory_briefs_account_kind_version_key"
    )
    op.create_check_constraint("memory_briefs_kind_check", "memory_briefs", "kind in ('USER','MEMORY')")
    op.create_check_constraint(BODY, "memory_briefs", "char_length(body) <= 4000")
