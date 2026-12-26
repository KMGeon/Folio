"""낱말 검색이 대소문자를 가리지 않게: 소문자로 바꾼 글에 pg_bigm 색인을 더한다

- memory_chunks lower(text) pg_bigm GIN: 검색의 낱말 후보 (lower(text) LIKE likequery(낱말))
- memory_episodes lower(body) pg_bigm GIN: 목록 검색 q (GET /episodes?q=)

pg_bigm은 대소문자를 가린다. 질문의 낱말은 소문자로 바꿔 견주므로, 대문자가 든 채 저장된 낱말(오류 코드, 환경 변수 이름)은
지금까지 걸리지 않았다. 옛 색인(memory_chunks_bigm, memory_episodes_body_bigm)은 그대로 둔다: 배포하는 동안 옛 코드가 쓴다.

Revision ID: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("memory_chunks_lower_bigm", "memory_chunks", [sa.text("lower(text) gin_bigm_ops")], postgresql_using="gin")
    op.create_index("memory_episodes_body_lower_bigm", "memory_episodes", [sa.text("lower(body) gin_bigm_ops")], postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("memory_episodes_body_lower_bigm", "memory_episodes")
    op.drop_index("memory_chunks_lower_bigm", "memory_chunks")
