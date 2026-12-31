"""사용량을 계정과 쓰임으로 찾는 색인: 홈의 추이(찾은 횟수)와 사용량 화면의 드림 비용이 한 쓰임만 기간으로 센다

색인을 더하기만 한다. memory_usage 하나만 잠근다.

Revision ID: 0030
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("memory_usage_purpose", "memory_usage", ["account", "purpose", "created_at"])


def downgrade() -> None:
    op.drop_index("memory_usage_purpose", "memory_usage")
