"""우편함 버전 동기화: 원하는 판 표 + 에이전트 보고 칸 (0004_inbox_release.sql 그대로 실행)

Revision ID: 0004
Revises: 0003
"""

import pathlib

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (pathlib.Path(__file__).parent / "0004_inbox_release.sql").read_text("utf-8")
    op.get_bind().exec_driver_sql(sql.replace("%", "%%"))


def downgrade() -> None:
    op.execute(
        "alter table app.inbox_agent_profiles"
        " drop column check_detail, drop column check_ok, drop column checked_at,"
        " drop column handoff_version, drop column version"
    )
    op.execute("drop table app.inbox_release")
