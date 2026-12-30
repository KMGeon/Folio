"""노트가 누구 말에서 나왔는지: 사용자가 직접 말함 · 짐작 · 자동 지시

드림이 주인의 선호를 셀 때 AI가 짐작한 것과 자동 실행의 지시를 주인의 말로 세지 않게 한다.
비어 있어도 되는 칸을 더하기만 하는 변경이라 옛 코드가 그대로 돌고, 이미 있는 노트는 빈 칸(모름)으로 남는다.

Revision ID: 0012
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table memory_episodes add column origin text check (origin in ('user','inferred','automation'))")


def downgrade() -> None:
    op.execute("alter table memory_episodes drop column origin")
