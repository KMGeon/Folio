"""schema app 처음 구조 (0001_app.sql 그대로 실행)

Revision ID: 0001
"""

import pathlib

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (pathlib.Path(__file__).parent / "0001_app.sql").read_text("utf-8")
    op.get_bind().exec_driver_sql(sql.replace("%", "%%"))


def downgrade() -> None:
    raise NotImplementedError("처음 구조는 되돌리지 않는다")
