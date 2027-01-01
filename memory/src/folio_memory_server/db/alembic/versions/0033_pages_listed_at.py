"""페이지에 '목록의 그 줄이 마지막으로 바뀐 때'를 적는다

드림은 요청 글에 이 칸의 모든 페이지를 제목과 요약으로 늘어놓는다. 이 목록이 호출마다 같은 글이어야
회사의 캐시가 그 부분을 다시 읽는다. 고친 때(updated_at) 순서로 놓으면 본문만 고쳐도 그 페이지가 자리를 옮겨 목록이 달라진다.

listed_at은 목록의 그 줄(종류·slug·제목·요약)이나 그 페이지가 목록에 드는지(칸·상태)가 바뀔 때만 지금으로 바뀐다.
이 칸이 오래된 것부터 놓으면 줄이 바뀐 페이지만 맨 뒤로 가고 그 앞은 그대로다.

- 바뀌었는지는 DB가 본다. 페이지를 고치는 길(드림 · 카드 · 돌아보기 · 사람)이 여럿이라 코드마다 챙기면 빠뜨린다.
- 지난 페이지는 고친 때로 채운다. 본문만 고친 페이지는 실제보다 늦게 적히지만 순서를 정하는 데만 쓰는 값이다.

memory_pages 하나만 잠근다. 페이지는 많아야 몇천 장이라 채우는 데 1초가 걸리지 않는다.

Revision ID: 0033
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table memory_pages add column listed_at timestamptz")
    op.execute("update memory_pages set listed_at = updated_at")
    op.execute("alter table memory_pages alter column listed_at set default now(), alter column listed_at set not null")
    op.execute(
        """
        create function memory_pages_listed() returns trigger language plpgsql as $$
        begin
          if (new.type, new.slug, new.title, new.summary, new.profile, new.status)
             is distinct from (old.type, old.slug, old.title, old.summary, old.profile, old.status) then
            new.listed_at := now();
          end if;
          return new;
        end $$
        """
    )
    # 부르는 쪽 search_path와 상관없이 같게 돈다 (0002)
    op.execute("alter function memory_pages_listed() set search_path from current")
    op.execute("create trigger memory_pages_listed before update on memory_pages for each row execute function memory_pages_listed()")


def downgrade() -> None:
    op.execute("drop trigger memory_pages_listed on memory_pages")
    op.execute("drop function memory_pages_listed()")
    op.execute("alter table memory_pages drop column listed_at")
