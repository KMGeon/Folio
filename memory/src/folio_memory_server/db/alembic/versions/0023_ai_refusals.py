"""AI 회사가 잔액이 없다고 거절한 것을 가려 적는다

잔액이 0인 키와 잠깐 붐비는 회사는 사람이 할 일이 다른데, 둘 다 '한도를 넘음'이거나 '그 밖'이었다. 작업이 실패한 까닭에 no_credit을 더하고,
회사마다 마지막으로 거절당한 때와 까닭을 한 줄씩 적는다. 기억 내용과 회사가 보낸 오류 글은 적지 않는다.
받아 주는 값을 늘리고 새 표를 더하기만 해서 옛 코드가 그대로 돈다. 이미 실패한 작업의 까닭은 고치지 않는다.

Revision ID: 0023
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

OLD = "'key_refused','rate_limited','unreachable','other'"


def _failures(values: str) -> None:
    op.execute("alter table memory_jobs drop constraint memory_jobs_failure_check")
    op.execute(f"alter table memory_jobs add constraint memory_jobs_failure_check check (failure in ({values}))")


def upgrade() -> None:
    _failures(OLD + ",'no_credit'")
    op.execute(
        f"""
        create table memory_ai_refusals (
          provider   text primary key check (provider in ('openai','anthropic','gemini','voyage')),
          reason     text not null check (reason in ({OLD},'no_credit')),
          refused_at timestamptz not null default now()
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table memory_ai_refusals")
    op.execute("update memory_jobs set failure = 'rate_limited' where failure = 'no_credit'")
    _failures(OLD)
