"""브리프 에이전트 칸 목록: 브리프를 받아 간 에이전트를 적어 둔다

토큰은 server에만 있어 memory는 어떤 에이전트가 있는지 모른다. 에이전트가 세션 시작 때
GET /brief로 자기 브리프를 받으면 여기 이름이 남고, 그 이름으로 칸이 생긴다.

Revision ID: 0006
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table memory_brief_agents (
          account    text not null,
          agent      text not null check (agent ~ '^[a-z0-9][a-z0-9-]{0,39}$' and agent <> 'shared'),
          first_seen timestamptz not null default now(),
          last_seen  timestamptz not null default now(),
          primary key (account, agent)
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table memory_brief_agents")
