"""처음 구조: 표 13개 + 덧붙이기만 가드 + 트리거 + 색인 (0001_init.sql 그대로 실행)

Revision ID: 0001
"""

import pathlib

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (pathlib.Path(__file__).parent / "0001_init.sql").read_text("utf-8")
    # 드라이버가 %를 자리표시자로 읽지 않게 %% 로 (plpgsql raise 문에 % 가 있다)
    op.get_bind().exec_driver_sql(sql.replace("%", "%%"))


def downgrade() -> None:
    raise NotImplementedError("처음 구조는 되돌리지 않는다 (덧붙이기만 원칙)")
