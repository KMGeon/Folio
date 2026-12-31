"""저장 상태 점검: 데이터가 규칙대로 저장돼 있는지 SQL로 확인한다 (읽기만 함).

각 검사는 "어긋난 행 수"를 센다. 0이면 정상. 운영에서 주기적으로 돌리거나 백업 복원 뒤에 돌린다.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text

from folio_memory_server.db.pool import Database
from folio_memory_server.pages.marks import HELD_LIMIT

CHECKS: list[tuple[str, str, str]] = [
    (
        "episode_without_chunks",
        "모든 에피소드는 색인 조각이 1개 이상",
        """select count(*) from memory_episodes e
        where not exists (select 1 from memory_chunks c where c.source_type='episode' and c.source_id=e.id)""",
    ),
    (
        "episode_chunks_lossy",
        "에피소드 조각을 이으면 본문과 같다 (공백 무시)",
        """select count(*) from memory_episodes e
        join lateral (select string_agg(text, '' order by chunk_index) as t from memory_chunks c
                      where c.source_type='episode' and c.source_id=e.id) j on true
        where regexp_replace(e.body, '[[:space:]]', '', 'g') <> regexp_replace(coalesce(j.t, ''), '[[:space:]]', '', 'g')""",
    ),
    (
        "episode_hash_mismatch",
        "에피소드 content_hash = sha256(본문) (가린 것 제외)",
        """select count(*) from memory_episodes
        where redacted_at is null and content_hash <> encode(sha256(convert_to(body, 'UTF8')), 'hex')""",
    ),
    (
        "chunk_hash_mismatch",
        "조각 content_hash = sha256(조각 글)",
        """select count(*) from memory_chunks where content_hash <> encode(sha256(convert_to(text, 'UTF8')), 'hex')""",
    ),
    (
        "orphan_chunks",
        "조각의 원본(에피소드·페이지)이 있다",
        """select count(*) from memory_chunks c where
        (c.source_type='episode' and not exists (select 1 from memory_episodes e where e.id=c.source_id)) or
        (c.source_type='page' and not exists (select 1 from memory_pages p where p.id=c.source_id))""",
    ),
    (
        "chunk_profile_mismatch",
        "조각의 profile = 원본의 profile",
        """select count(*) from memory_chunks c
        left join memory_episodes e on c.source_type='episode' and e.id=c.source_id
        left join memory_pages p on c.source_type='page' and p.id=c.source_id
        where c.profile is distinct from coalesce(e.profile, p.profile)""",
    ),
    (
        "merged_page_with_chunks",
        "합쳐진 페이지는 검색 조각이 없다",
        """select count(*) from memory_pages p where p.status='merged'
        and exists (select 1 from memory_chunks c where c.source_type='page' and c.source_id=p.id)""",
    ),
    (
        "active_page_without_chunks",
        "살아 있는 페이지는 조각이 있다",
        """select count(*) from memory_pages p where p.status<>'merged'
        and not exists (select 1 from memory_chunks c where c.source_type='page' and c.source_id=p.id)""",
    ),
    (
        "page_version_history_gap",
        "페이지 version마다 이력이 1개씩 있다",
        """select count(*) from memory_pages p
        where p.version <> (select count(*) from memory_page_history h where h.page_id=p.id)
           or p.version <> (select max(version) from memory_page_history h where h.page_id=p.id)""",
    ),
    (
        "mark_version_ahead",
        "used 표시의 page_version <= 페이지 version",
        """select count(*) from memory_episode_marks m join memory_pages p on p.id=m.page_id where m.page_version > p.version""",
    ),
    (
        "embedding_model_mixed",
        "한 계정의 조각은 같은 임베딩 모델 (섞이면 재색인 필요)",
        """select greatest(count(distinct embed_model) - 1, 0) from memory_chunks""",
    ),
    (
        "extract_cursor_ahead",
        "추출 진행 위치가 실제 줄보다 앞서지 않는다",
        """select count(*) from memory_session_extracts x
        where x.through_line_id > (select coalesce(max(id),0) from memory_raw_lines l where l.account=x.account and l.session_id=x.session_id)""",
    ),
    (
        "stuck_jobs",
        "15분 넘게 running인 작업",
        """select count(*) from memory_jobs where status='running' and locked_at < now() - interval '15 minutes'""",
    ),
    (
        "stuck_dream_runs",
        "1시간 넘게 running인 드림",
        """select count(*) from memory_runs where status='running' and started_at < now() - interval '1 hour'""",
    ),
    (
        "held_not_reread",
        "다시 읽을 때가 이틀 넘게 지난 보류 노트 (드림은 하루 뒤에 다시 읽는다. 남아 있으면 드림이 돌지 않는 것이다)",
        f"""select count(*) from memory_episode_marks m join memory_episodes e on e.id = m.episode_id
        where m.outcome='held' and m.tries < {HELD_LIMIT} and e.kind <> 'legacy' and m.marked_at < now() - interval '2 days'""",
    ),
]

STATS = {
    "episodes": "select count(*) from memory_episodes",
    "raw_lines": "select count(*) from memory_raw_lines",
    "pages": "select count(*) from memory_pages where status<>'merged'",
    "chunks": "select count(*) from memory_chunks",
    "failed_jobs": "select count(*) from memory_jobs where status='failed'",
}


@dataclass
class Result:
    name: str
    description: str
    bad: int

    @property
    def ok(self) -> bool:
        return self.bad == 0


def run(db: Database) -> dict:
    # 집계 점검은 SQL 그대로 둔다 (여러 표를 가로지르는 count라 SQL이 더 읽기 쉽다)
    with db.tx() as s:
        s.execute(text("set local transaction_read_only = on"))
        results = [Result(n, d, s.scalar(text(sql))) for n, d, sql in CHECKS]
        stats = {k: s.scalar(text(sql)) for k, sql in STATS.items()}
    return {
        "ok": all(r.ok for r in results),
        "stats": stats,
        "checks": [{"name": r.name, "description": r.description, "bad": r.bad, "ok": r.ok} for r in results],
    }
