"""찾기 한 번에 한 줄을 남긴다

누가 기억을 얼마나 찾는지, 저절로 찾은 것인지, 찾으면 나오는지를 알 길이 없었다. 사용량(memory_usage)은 AI 호출만 적어
에이전트를 모르고, 낱말로만 찾은 것은 빠진다. 찾은 말과 찾은 기억은 적지 않는다.
새 표를 더하기만 해서 옛 코드가 그대로 돈다.

Revision ID: 0022
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table memory_recalls (
          id         bigserial primary key,
          account    text not null,
          profile    profile_name not null,
          agent      text,
          tool       text,
          auto       boolean not null,
          hits       smallint not null,
          took_ms    integer not null,
          created_at timestamptz not null default now()
        );
        create index memory_recalls_account on memory_recalls (account, created_at);
        """
    )


def downgrade() -> None:
    op.execute("drop table memory_recalls")
