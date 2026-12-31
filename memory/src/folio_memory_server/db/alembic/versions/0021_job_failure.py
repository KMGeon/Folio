"""작업이 실패한 까닭의 종류를 남긴다

memory_jobs.last_error에는 기억 내용이 섞일 수 있어 화면에 보내지 않는다. 화면에는 AI가 키를 거절했는지, 한도를 넘었는지, 닿지 않는지,
그 밖인지만 알리면 된다. 비어 있어도 되는 칸을 더하기만 해서 옛 코드가 그대로 돈다. 이미 실패한 작업은 빈 칸으로 남고 '그 밖'으로 읽는다.
memory_jobs 하나만 잠근다 (0017의 설명).

Revision ID: 0021
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table memory_jobs add column failure text check (failure in ('key_refused','rate_limited','unreachable','other'))")


def downgrade() -> None:
    op.execute("alter table memory_jobs drop column failure")
