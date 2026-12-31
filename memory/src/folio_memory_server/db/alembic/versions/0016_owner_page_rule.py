"""본인 페이지 규칙은 entity/me 하나만 지킨다

본인 페이지는 personal 밖에 두거나 공용으로 올리지 않는다. 규칙에 든 이름을 코드(pages/schemas.py의 OWNER_SLUGS)와 같게 한다:
둘이 다르면 드림이 쓴 페이지가 DB에서 거절되어 드림 한 번이 통째로 되돌아가고, 같은 유료 호출을 되풀이한다.
memory_pages 하나만 잠근다. 페이지의 글·버전·근거는 건드리지 않는다.

Revision ID: 0016
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "alter table memory_pages drop constraint memory_pages_owner_private, add constraint memory_pages_owner_private "
        "check (not (type = 'entity' and slug = 'me') or profile is not distinct from 'personal')"
    )


def downgrade() -> None:
    """규칙을 그대로 둔다. 앞 판의 코드가 더 많은 이름을 거르므로 이 규칙과도 맞고, 되돌리다 이미 있는 페이지가 걸릴 일도 없다."""
