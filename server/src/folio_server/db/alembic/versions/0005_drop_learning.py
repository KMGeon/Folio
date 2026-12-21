"""배움(책·원칙) 제거: 책·원칙 글과 그 둘만 쓰던 칸을 지운다 (0005_drop_learning.sql 그대로 실행)

지운 글은 돌아오지 않는다: downgrade 는 빈 칸과 규칙만 되살린다.

Revision ID: 0005
Revises: 0004
"""

import pathlib

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (pathlib.Path(__file__).parent / "0005_drop_learning.sql").read_text("utf-8")
    op.get_bind().exec_driver_sql(sql.replace("%", "%%"))


def downgrade() -> None:
    op.execute(
        """
        alter table app.library_docs drop constraint library_docs_kind_check;
        alter table app.library_docs
          add constraint library_docs_kind_check check (kind in ('skill', 'principle', 'guide', 'note', 'book')),
          add column author text not null default '' check (char_length(author) <= 120),
          add column reading_status text check (reading_status in ('todo', 'reading', 'done')),
          add column finished_on date,
          add column source_id uuid references app.library_docs(id) on delete set null,
          add column source_note text not null default '' check (char_length(source_note) <= 200);
        alter table app.library_docs
          add constraint library_docs_reading_status_is_for_books check ((kind = 'book') = (reading_status is not null)),
          add constraint library_docs_finished_on_needs_done check (finished_on is null or reading_status = 'done'),
          add constraint library_docs_source_is_for_principles check (source_id is null or kind = 'principle');
        create index library_docs_source_idx on app.library_docs(source_id) where source_id is not null;
        """
    )
