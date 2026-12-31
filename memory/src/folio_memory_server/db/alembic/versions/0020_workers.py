"""작업자가 살아 있다는 신호를 남긴다

작업자는 바깥 포트가 없고 DB에도 흔적이 없어, 멈춰도 화면이 알 수 없었다. 작업자마다 한 줄에 마지막 신호를 적는다.
새 표를 더하기만 해서 옛 코드가 그대로 돈다.

Revision ID: 0020
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("create table memory_workers (worker_id text primary key, seen_at timestamptz not null default now())")


def downgrade() -> None:
    op.execute("drop table memory_workers")
