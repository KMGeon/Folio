"""사용량에 캐시에서 읽은 토큰과 캐시에 쓴 토큰을 따로 적는다

요청 글의 앞부분을 회사의 캐시에 두면 같은 입력 토큰이라도 값이 다르다: 캐시에서 읽은 것은 싸고, 캐시에 쓴 것은 비싸다.
input_tokens는 지금처럼 그 호출이 읽은 전체이고, 새 두 칸은 그 가운데 캐시에서 읽은 몫과 캐시에 쓴 몫이다.

칸을 더하기만 한다. 기본값이 상수라 표를 다시 쓰지 않고, 지난 줄은 0이 된다.

Revision ID: 0032
"""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("cache_read_tokens", "cache_write_tokens"):
        op.add_column("memory_usage", sa.Column(name, sa.BigInteger, nullable=False, server_default=sa.text("0")))


def downgrade() -> None:
    op.drop_column("memory_usage", "cache_write_tokens")
    op.drop_column("memory_usage", "cache_read_tokens")
