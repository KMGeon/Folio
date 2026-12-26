"""작업 결과 칸: 뒤 작업(추출·드림)이 무엇을 했는지 남긴다

- memory_jobs.result: 성공한 작업이 돌려준 값. 추출이면 만든 노트 수와 버린 노트 수가 들어 있어 통계(/stats)가 읽는다.

지금까지는 작업이 끝나면 결과가 사라져, 추출이 노트를 몇 개 버렸는지 볼 방법이 없었다.
비어 있어도 되는 칸을 더하기만 하는 변경이라 옛 코드가 그대로 돌고, 이미 끝난 작업은 빈 칸으로 남는다.

Revision ID: 0010
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("memory_jobs", sa.Column("result", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("memory_jobs", "result")
