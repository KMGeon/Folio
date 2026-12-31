"""원문 줄을 시각으로 찾는 색인

한 일은 하루의 줄을 모아 읽는데, 원문의 색인은 대화 기준뿐이라 날짜로 찾으면 표를 다 읽는다. 줄의 시각은 ts, 없으면 받은 때다.
색인을 더하기만 하고 줄은 건드리지 않는다. memory_raw_lines 하나만 잠근다 (0017의 설명).

Revision ID: 0025
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("create index memory_raw_lines_when on memory_raw_lines (coalesce(ts, received_at))")


def downgrade() -> None:
    op.execute("drop index memory_raw_lines_when")
