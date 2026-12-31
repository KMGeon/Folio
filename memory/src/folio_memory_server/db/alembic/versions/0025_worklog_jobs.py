"""작업 종류에 한 일 정리(worklog)를 더한다

작업 큐가 받는 종류에 값을 하나 더한다. 이미 있는 작업은 그대로다. memory_jobs 하나만 잠근다 (0017의 설명).

Revision ID: 0025
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

KINDS = "'extract','dream','reindex','redact','purge','switch_index','review'"


def _job_kinds(values: str) -> None:
    op.execute(
        f"alter table memory_jobs drop constraint memory_jobs_kind_check, add constraint memory_jobs_kind_check check (kind in ({values}))"
    )


def upgrade() -> None:
    _job_kinds(KINDS + ",'worklog'")


def downgrade() -> None:
    op.execute("delete from memory_jobs where kind = 'worklog'")
    _job_kinds(KINDS)
