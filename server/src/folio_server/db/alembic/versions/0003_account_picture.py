"""계정의 Google 프로필 사진 주소 (0003_account_picture.sql 그대로 실행)

Revision ID: 0003
Revises: 0002
"""

import pathlib

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (pathlib.Path(__file__).parent / "0003_account_picture.sql").read_text("utf-8")
    op.get_bind().exec_driver_sql(sql.replace("%", "%%"))


def downgrade() -> None:
    op.execute("alter table app.accounts drop column picture_url")
