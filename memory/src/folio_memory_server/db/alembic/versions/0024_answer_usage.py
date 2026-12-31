"""기억에 물어보기의 사용량을 따로 적는다

기억 화면에서 물으면 AI가 찾은 기억을 읽고 답한다. 그 호출과 추천 질문을 만드는 호출을 memory_usage에 answer로 적는다.
받는 이름을 하나 늘리기만 해서 옛 코드가 그대로 돈다.

Revision ID: 0024
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

PURPOSE = "memory_usage_purpose_check"
OLD = "'extract','dream','embed','recall_embed','rerank','standup','check'"
NEW = OLD + ",'answer'"


def upgrade() -> None:
    op.drop_constraint(PURPOSE, "memory_usage", type_="check")
    op.create_check_constraint(PURPOSE, "memory_usage", f"purpose in ({NEW})")


def downgrade() -> None:
    op.execute("delete from memory_usage where purpose = 'answer'")
    op.drop_constraint(PURPOSE, "memory_usage", type_="check")
    op.create_check_constraint(PURPOSE, "memory_usage", f"purpose in ({OLD})")
