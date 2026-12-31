"""사용량의 쓰임에 한 일 정리(worklog)를 더한다

사용량이 받는 쓰임에 값을 하나 더한다. 이미 있는 기록은 그대로다. memory_usage 하나만 잠근다 (0017의 설명).

Revision ID: 0027
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

PURPOSES = "'extract','dream','embed','recall_embed','rerank','standup','check','answer'"


def _usage_purposes(values: str) -> None:
    op.execute(
        "alter table memory_usage drop constraint memory_usage_purpose_check, "
        f"add constraint memory_usage_purpose_check check (purpose in ({values}))"
    )


def upgrade() -> None:
    _usage_purposes(PURPOSES + ",'worklog'")


def downgrade() -> None:
    op.execute("delete from memory_usage where purpose = 'worklog'")
    _usage_purposes(PURPOSES)
