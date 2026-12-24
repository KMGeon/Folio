"""아이디·비밀번호 로그인, 계정 정지, 로그인 시도 제한 (0006_password_login.sql 그대로 실행)

Revision ID: 0006
Revises: 0005
"""

import pathlib

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (pathlib.Path(__file__).parent / "0006_password_login.sql").read_text("utf-8")
    op.get_bind().exec_driver_sql(sql.replace("%", "%%"))


def downgrade() -> None:
    op.execute("drop table app.login_attempts")
    op.execute("alter table app.accounts drop column password_hash, drop column disabled_at")
