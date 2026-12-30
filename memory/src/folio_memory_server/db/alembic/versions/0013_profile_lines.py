"""나 프로필의 줄과 그 근거 노트: 드림이 공용 브리프를 승인 없이 고칠 수 있게

- memory_profile_lines: 줄 하나가 한 행. 고치거나 내려도 행을 지우지 않고 상태만 바꾼다 (가리기·계정 지우기만 예외)
- memory_profile_evidence: 줄과 근거 노트

표를 더하기만 하는 변경이라 옛 코드가 그대로 돈다. 이미 있는 공용 브리프는 건드리지 않는다:
줄이 하나도 없으면 드림이 그 브리프를 고치지 않고, `folio-memory-server profile-seed`로 옮긴 뒤부터 고친다.

Revision ID: 0013
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table memory_profile_lines (
          id          bigserial primary key,
          account     text not null,
          section     text not null check (section in ('me','preference','correction')),
          body        text not null check (char_length(body) between 1 and 6000),
          origin      text not null check (origin in ('user','inferred')),
          status      text not null check (status in ('candidate','active','demoted','replaced','removed')),
          replaced_by bigint references memory_profile_lines(id) on delete set null,
          created_at  timestamptz not null default now(),
          evidence_at timestamptz not null default now()
        )
        """
    )
    op.execute("create index memory_profile_lines_account on memory_profile_lines (account, id)")
    op.execute(
        """
        create table memory_profile_evidence (
          line_id    bigint not null references memory_profile_lines(id) on delete cascade,
          episode_id bigint not null references memory_episodes(id) on delete cascade,
          primary key (line_id, episode_id)
        )
        """
    )
    op.execute("create index memory_profile_evidence_episode on memory_profile_evidence (episode_id)")


def downgrade() -> None:
    op.execute("drop table memory_profile_evidence")
    op.execute("drop table memory_profile_lines")
