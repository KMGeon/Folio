"""실행이 드림인지 돌아보기인지를 남긴다

돌아보기도 드림과 같은 실행 표를 써서 같은 칸에서 둘이 함께 돌지 않는다. 종류를 남겨야 "마지막 드림"과 하루 돌아보기 횟수를 따로 센다.
기본값이 있는 칸을 더하기만 해서 옛 코드가 그대로 돌고, 이미 있는 실행은 모두 드림으로 남는다. memory_runs 하나만 잠근다 (0017의 설명).

Revision ID: 0018
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table memory_runs add column kind text not null default 'dream' check (kind in ('dream','review'))")


def downgrade() -> None:
    op.execute("alter table memory_runs drop column kind")
