"""기억의 꼬리표를 둘로: agent는 에이전트 이름, tool은 그 에이전트가 돈 프로그램

비어 있어도 되는 칸을 더하기만 하는 변경이라 옛 코드가 그대로 돌고, 이미 있는 원문 줄과 노트는 빈 칸(모름)으로 남는다.

Revision ID: 0014
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 가리기(privacy/service.py)와 같은 순서로 잠근다: 에피소드 먼저. 거꾸로면 겹칠 때 서로 기다리다 멈춘다(교착)
    op.execute("alter table memory_episodes add column tool text")
    op.execute("alter table memory_raw_lines add column tool text")


def downgrade() -> None:
    op.execute("alter table memory_episodes drop column tool")
    op.execute("alter table memory_raw_lines drop column tool")
