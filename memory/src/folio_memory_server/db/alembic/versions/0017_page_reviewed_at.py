"""페이지를 마지막으로 돌아본 때를 남긴다

드림은 새 노트와 가까운 페이지만 본다. 겹친 페이지와 어긋난 사실을 찾는 돌아보기(pages/review.py)는 페이지마다 마지막으로 본 때가 있어야
고친 페이지와 한 번도 보지 않은 페이지를 골라 볼 수 있다. 비어 있어도 되는 칸을 더하기만 해서 옛 코드가 그대로 돈다.

돌아보기에 필요한 변경은 표마다 마이그레이션을 나눴다 (0017 페이지 · 0018 실행 · 0019 작업). 마이그레이션은 하나씩 커밋되므로
한 번에 표 하나만 잠근다. 여러 표를 한 트랜잭션에서 잠그면, 배포 중에 그 표들을 다른 순서로 쓰는 옛 작업자와 서로 기다리다 멈출 수 있다.

Revision ID: 0017
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table memory_pages add column reviewed_at timestamptz")


def downgrade() -> None:
    op.execute("alter table memory_pages drop column reviewed_at")
