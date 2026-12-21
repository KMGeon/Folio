"""페이지 고정(pinned) + 카드 상태 invalid

- memory_pages.pinned: 드림과 카드 자동 반영이 건드리지 않는 페이지 (mem0 immutable)
- memory_cards.status에 invalid: 내용 모양이 틀려 자동 반영하지 못한 카드

Revision ID: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


STATUS = "memory_cards_status_check"


def upgrade() -> None:
    op.add_column("memory_pages", sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.drop_constraint(STATUS, "memory_cards", type_="check")
    op.create_check_constraint(STATUS, "memory_cards", "status in ('pending','applied','rejected','stale','invalid')")


def downgrade() -> None:
    op.execute("update memory_cards set status = 'stale' where status = 'invalid'")
    op.drop_constraint(STATUS, "memory_cards", type_="check")
    op.create_check_constraint(STATUS, "memory_cards", "status in ('pending','applied','rejected','stale')")
    op.drop_column("memory_pages", "pinned")
