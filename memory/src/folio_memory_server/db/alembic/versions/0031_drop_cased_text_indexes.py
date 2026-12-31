"""쓰이지 않는 옛 낱말 색인을 지운다

0011이 소문자로 바꾼 글의 색인을 더하면서, 배포하는 동안 옛 코드가 쓰라고 남겨 둔 것이다. 그 뒤로 이 색인을 쓰는 문장이 없다.
글자 색인은 노트와 조각을 쓸 때마다 고쳐야 해서, 남겨 두면 쓰기만 느리게 한다.

Revision ID: 0031
"""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("drop index memory_chunks_bigm")
    op.execute("drop index memory_episodes_body_bigm")


def downgrade() -> None:
    op.execute("create index memory_chunks_bigm on memory_chunks using gin (text gin_bigm_ops)")
    op.execute("create index memory_episodes_body_bigm on memory_episodes using gin (body gin_bigm_ops)")
