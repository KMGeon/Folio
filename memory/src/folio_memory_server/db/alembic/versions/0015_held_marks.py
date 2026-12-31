"""보류 표시에 까닭·횟수·기다리는 페이지를 남긴다

보류한 노트를 끝없이 다시 읽지 않으려면 몇 번 보류했는지와 왜 보류했는지를 알아야 한다.
고정한 페이지 때문에 일회성으로 남긴 노트는 그 페이지를 적어 두었다가, 고정을 풀면 다시 읽는다.
칸을 더하기만 하는 변경이라 옛 코드가 그대로 돈다. 이미 있는 표시는 1번째, 까닭 모름으로 남는다.

Revision ID: 0015
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 드림이 쓰는 순서(페이지 → 표시)대로 잠근다. 새 칸의 외래 키는 표시를 잠근 뒤에 페이지를 잠그므로,
    # 배포 중에 옛 작업자의 드림과 겹치면 서로 기다리다 한쪽이 실패한다
    op.execute("lock table memory_pages in share row exclusive mode")
    op.execute(
        """alter table memory_episode_marks
             add column tries integer not null default 1 check (tries >= 1),
             add column reason text,
             add column about_page_id bigint references memory_pages(id) on delete set null"""
    )


def downgrade() -> None:
    op.execute("alter table memory_episode_marks drop column about_page_id, drop column reason, drop column tries")
