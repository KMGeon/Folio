"""mem0 호환 계층의 사건·사용 횟수 표 (0002_mem0_compat.sql 그대로 실행)

Revision ID: 0002
Revises: 0001
"""

import pathlib

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (pathlib.Path(__file__).parent / "0002_mem0_compat.sql").read_text("utf-8")
    op.get_bind().exec_driver_sql(sql.replace("%", "%%"))


def downgrade() -> None:
    op.execute("drop table app.mem0_compat_calls")
    op.execute("drop table app.mem0_events")
