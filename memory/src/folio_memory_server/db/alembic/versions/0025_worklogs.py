"""한 일: 대화 원문을 읽어 정리한 하루와 주

- memory_worklogs: 계정 × 칸 × 하루(또는 주)마다 한 판. 어디까지 읽었는지(read), 대화별 조각(pieces), 합친 정리(body)를 담는다.
- memory_worklog_since: 이 기능을 켠 때. 그 전의 날은 저절로 정리하지 않는다. 업데이트하자마자 지난 대화를 모두 AI에 보내지 않게 한다.

한 일에 필요한 변경은 표마다 나눴다 (0025 새 표 · 0026 작업 · 0027 사용량 · 0028 원문 색인). 한 번에 표 하나만 잠근다 (0017의 설명).
새 표에서 전부터 있던 표로 외래 키를 걸지 않는다. 걸면 그 표도 잠근다.

Revision ID: 0025
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table memory_worklogs (
          id           bigserial primary key,
          account      text not null,
          profile      profile_name not null,
          span         text not null check (span in ('day','week')),
          day          date not null,
          read         jsonb not null default '{}',
          pieces       jsonb not null default '[]',
          body         jsonb,
          stale        boolean not null default true,
          model        text,
          generated_at timestamptz,
          constraint memory_worklogs_day unique (account, profile, span, day)
        );
        create table memory_worklog_since (
          id    smallint primary key default 1 check (id = 1),
          since timestamptz not null default now()
        );
        insert into memory_worklog_since (id) values (1);
        """
    )


def downgrade() -> None:
    op.execute("drop table memory_worklog_since")
    op.execute("drop table memory_worklogs")
