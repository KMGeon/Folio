"""페이지 정리(드림)의 회사를 노트 뽑기와 따로 고른다

llm_provider는 노트 뽑기의 회사가 된다. dream_provider가 비어 있으면 예전처럼 llm_provider를 같이 쓴다.
추가만 하는 변경이라 옛 코드가 그대로 돈다.

Revision ID: 0009
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

PROVIDERS = "'openai','anthropic','gemini','voyage'"


def upgrade() -> None:
    op.execute(f"alter table memory_ai_settings add column dream_provider text check (dream_provider in ({PROVIDERS}))")


def downgrade() -> None:
    op.execute("alter table memory_ai_settings drop column dream_provider")
