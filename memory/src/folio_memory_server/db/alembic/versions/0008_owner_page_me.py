"""주인 본인 페이지의 이름을 entity/me로: 누가 설치하든 같은 규칙(R1: 공용으로 올리지 않는다)이 걸리게 한다

옛 이름(kim-mugeon) 페이지는 이름만 바뀐다. 본문·버전·근거는 그대로다.
같은 칸에 entity/me가 이미 있으면 그 페이지는 두고, 옛 이름 페이지도 R1이 계속 지킨다.

Revision ID: 0008
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

OLD = "kim-mugeon"


def _guard(slugs: str) -> None:
    op.execute("alter table memory_pages drop constraint if exists memory_pages_owner_private")
    op.execute(
        f"alter table memory_pages add constraint memory_pages_owner_private "
        f"check (not (type = 'entity' and slug in ({slugs})) or profile is not distinct from 'personal')"
    )


def _rename(old: str, new: str) -> None:
    # 임시 표를 쓰지 않는다: 배포의 DB 계정(selfhost/db/init.sh)에는 임시 표를 만들 권한이 없다
    op.execute(
        f"""
        do $$ declare ids bigint[]; begin
          select array_agg(id) into ids from memory_pages p where type = 'entity' and slug = '{old}' and not exists (
            select 1 from memory_pages q where q.account = p.account and q.profile is not distinct from p.profile
              and q.type = 'entity' and q.slug = '{new}');
          update memory_pages set slug = '{new}' where id = any(ids);
          -- 색인 조각의 머리글에도 이름이 있다. 벡터는 그대로 두어도 뜻이 거의 같다.
          update memory_chunks c set text = t.text, content_hash = encode(sha256(convert_to(t.text, 'UTF8')), 'hex')
            from (select id, '[entity/{new}]' || substr(text, length('[entity/{old}]') + 1) as text from memory_chunks
                  where source_type = 'page' and source_id = any(ids) and starts_with(text, '[entity/{old}]')) t
            where c.id = t.id;
        end $$
        """
    )


def upgrade() -> None:
    # 0001의 이름 없는 검사 규칙을 찾아 지운다 (Postgres가 붙인 이름은 설치마다 다를 수 있다)
    op.execute(
        f"""
        do $$ declare c text; begin
          for c in select conname from pg_constraint
                   where conrelid = 'memory_pages'::regclass and contype = 'c' and pg_get_constraintdef(oid) like '%{OLD}%'
          loop execute format('alter table memory_pages drop constraint %I', c); end loop;
        end $$
        """
    )
    # 다른 칸에 우연히 있던 entity/me는 본인 페이지가 아니다. 새 규칙에 걸리므로 이름을 비켜 준다
    op.execute(
        "update memory_pages set slug = 'me-' || coalesce(profile, 'shared') "
        "where type = 'entity' and slug = 'me' and profile is distinct from 'personal'"
    )
    _rename(OLD, "me")
    _guard(f"'me','{OLD}'")


def downgrade() -> None:
    op.execute("alter table memory_pages drop constraint memory_pages_owner_private")
    _rename("me", OLD)
    op.execute(f"alter table memory_pages add check (not (type = 'entity' and slug = '{OLD}') or profile is not distinct from 'personal')")
