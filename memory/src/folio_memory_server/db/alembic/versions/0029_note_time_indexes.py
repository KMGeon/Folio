"""노트를 시각으로, 보류 표시를 때로 찾는 색인

- memory_episodes (account, coalesce(occurred_at, received_at)): 홈의 활동·추이와 에이전트마다의 쓰임이 기간으로 센다
- memory_episodes (account, redacted_at), 가린 노트만: 추천 질문이 마지막으로 가린 때를 본다. 가린 노트는 적어 색인도 작다
- memory_episode_marks (marked_at), 보류만: 매분 도는 드림 예약과 상태 화면이 보류한 노트를 찾는다

색인을 더하기만 하고 줄은 건드리지 않는다. 드림과 같은 순서로 잠근다 (노트 → 표시).

Revision ID: 0029
"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("create index memory_episodes_when on memory_episodes (account, coalesce(occurred_at, received_at))")
    op.execute("create index memory_episodes_redacted on memory_episodes (account, redacted_at) where redacted_at is not null")
    op.execute("create index memory_episode_marks_held on memory_episode_marks (marked_at) where outcome = 'held'")


def downgrade() -> None:
    op.execute("drop index memory_episode_marks_held")
    op.execute("drop index memory_episodes_redacted")
    op.execute("drop index memory_episodes_when")
