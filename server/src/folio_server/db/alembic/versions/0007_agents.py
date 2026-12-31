"""에이전트 표와 처음 채우기 (0007_agents.sql 그대로 실행)

Revision ID: 0007
Revises: 0006
"""

import pathlib

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (pathlib.Path(__file__).parent / "0007_agents.sql").read_text("utf-8")
    op.get_bind().exec_driver_sql(sql.replace("%", "%%"))


def downgrade() -> None:
    op.execute("drop table app.agents")
