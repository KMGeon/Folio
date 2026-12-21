"""하루 스탠드업: 어제 한 일 · 오늘 할 일 · 막힌 일 (홈 화면)

- memory_standups: 계정 × profile(전체면 NULL) × 날짜(KST)마다 한 판. AI가 만들고 사람이 고친다.
- memory_usage.purpose에 standup

Revision ID: 0005
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

PURPOSE = "memory_usage_purpose_check"
OLD = "'extract','dream','embed','recall_embed','rerank'"
NEW = OLD + ",'standup'"


def upgrade() -> None:
    op.create_table(
        "memory_standups",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("account", sa.Text(), nullable=False),
        sa.Column("profile", sa.Text(), nullable=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("body", postgresql.JSONB(), nullable=False),
        sa.Column("episodes_read", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("account", "profile", "day", name="memory_standups_day", postgresql_nulls_not_distinct=True),
    )
    op.execute("alter table memory_standups alter column profile type profile_name")
    op.drop_constraint(PURPOSE, "memory_usage", type_="check")
    op.create_check_constraint(PURPOSE, "memory_usage", f"purpose in ({NEW})")


def downgrade() -> None:
    op.execute("delete from memory_usage where purpose = 'standup'")
    op.drop_constraint(PURPOSE, "memory_usage", type_="check")
    op.create_check_constraint(PURPOSE, "memory_usage", f"purpose in ({OLD})")
    op.drop_table("memory_standups")
