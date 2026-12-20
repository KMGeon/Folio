"""읽기 경로 색인 + 트리거 함수 search_path 고정

- memory_episodes (account, id): 계정 전체 최신순 목록·키셋 페이지 (GET /episodes)
- memory_episodes body pg_bigm GIN: 목록 검색 q (LIKE likequery)
- memory_jobs (locked_at) where running: 임대가 끝난 작업 다시 가져가기
- 트리거 함수는 부르는 쪽 search_path와 상관없이 자기 스키마 표를 찾게 search_path를 고정한다.

Revision ID: 0002
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

FUNCTIONS = ("memory_append_only_guard()", "memory_no_truncate()", "memory_marks_exclusive()")


def upgrade() -> None:
    op.create_index("memory_episodes_account_id", "memory_episodes", ["account", "id"])
    op.create_index(
        "memory_episodes_body_bigm", "memory_episodes", ["body"], postgresql_using="gin", postgresql_ops={"body": "gin_bigm_ops"}
    )
    op.create_index("memory_jobs_lease", "memory_jobs", ["locked_at"], postgresql_where="status = 'running'")
    for fn in FUNCTIONS:
        op.execute(f"alter function {fn} set search_path from current")


def downgrade() -> None:
    for fn in FUNCTIONS:
        op.execute(f"alter function {fn} reset search_path")
    op.drop_index("memory_jobs_lease", "memory_jobs")
    op.drop_index("memory_episodes_body_bigm", "memory_episodes")
    op.drop_index("memory_episodes_account_id", "memory_episodes")
