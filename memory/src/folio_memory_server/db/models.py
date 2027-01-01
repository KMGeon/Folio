"""DB 표의 타입 있는 정의 (SQLAlchemy 2.0). 쿼리는 이 클래스로 쓴다: select(Episode).where(Episode.profile == p).

- 열 이름·타입을 틀리면 pyright가 실행 전에 잡는다.
- 트리거·도메인·검사 규칙(덧붙이기만, 본인 페이지는 공용으로 올리지 않기 등)은 마이그레이션 SQL이 맡는다. 여기는 모양만.
- 표를 바꾸면 alembic 마이그레이션을 만들고, tests/test_models.py가 모델과 DB가 같은지 확인한다.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    column,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, DOMAIN, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBED_DIM = 1024
# profile 열은 DB에서 도메인 profile_name(text + 형식 검사)이다. 검사는 DB가 하고, 모델에서는 text로 다룬다.
PROFILE = Text()


def compare_type(context: Any, inspected_column: Any, metadata_column: Any, inspected_type: Any, metadata_type: Any):
    """Alembic 비교: DB의 도메인(profile_name over text)과 모델의 Text는 같은 것으로 본다."""
    if isinstance(inspected_type, DOMAIN) and isinstance(metadata_type, Text):
        return False
    return None


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text(),
        int: Integer(),
        bool: Boolean(),
        datetime: DateTime(timezone=True),
        uuid.UUID: UUID(as_uuid=True),
        dict[str, Any]: JSONB(),
    }


def _now() -> Any:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _lower_bigm(name: str, col: str) -> Index:
    """소문자로 바꾼 글에 건 pg_bigm 색인. 낱말을 `lower(글) LIKE …`로 견줘 대소문자를 가리지 않고 찾을 때 쓰인다 (0011)."""
    return Index(name, func.lower(column(col)).label("lowered"), postgresql_using="gin", postgresql_ops={"lowered": "gin_bigm_ops"})


class Key(Base):
    __tablename__ = "memory_keys"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    account: Mapped[str]
    name: Mapped[str]
    prefix: Mapped[str]
    key_hash: Mapped[str] = mapped_column(unique=True)
    profile: Mapped[str | None] = mapped_column(PROFILE)
    reads_shared: Mapped[bool] = mapped_column(server_default=text("false"))
    inject_briefs: Mapped[bool] = mapped_column(server_default=text("false"))
    agent: Mapped[str | None]
    created_at: Mapped[datetime] = _now()
    last_used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class RawLine(Base):
    __tablename__ = "memory_raw_lines"
    __table_args__ = (
        UniqueConstraint("account", "session_id", "line_uuid"),
        Index("memory_raw_lines_session", "account", "session_id", "id"),
        Index("memory_raw_lines_when", func.coalesce(column("ts"), column("received_at"))),  # 줄의 시각으로 하루를 찾는다 (0028)
        Index(  # 대화 전체의 첫 사용자 줄을 찾는다 (0028)
            "memory_raw_lines_first_said",
            "account",
            "session_id",
            func.coalesce(column("ts"), column("received_at")),
            "id",
            postgresql_where=text("role = 'user'"),
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    profile: Mapped[str] = mapped_column(PROFILE)
    key_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("memory_keys.id", ondelete="SET NULL"))
    agent: Mapped[str | None]
    tool: Mapped[str | None]  # 그 에이전트가 돈 프로그램 (claude-code·codex·mcp …). 비면 모름 (0014)
    repo: Mapped[str | None]
    session_id: Mapped[str]
    line_uuid: Mapped[str]
    role: Mapped[str]
    text: Mapped[str]
    ts: Mapped[datetime | None]
    received_at: Mapped[datetime] = _now()
    redacted_at: Mapped[datetime | None]
    redaction_reason: Mapped[str | None]


class Episode(Base):
    __tablename__ = "memory_episodes"
    __table_args__ = (
        UniqueConstraint("account", "idempotency_key"),
        CheckConstraint("kind in ('note','event','legacy')"),
        CheckConstraint("origin in ('user','inferred','automation')"),
        Index("memory_episodes_scope", "account", "profile", "id"),
        Index("memory_episodes_session", "account", "session_id"),
        Index("memory_episodes_account_id", "account", "id"),
        Index("memory_episodes_when", "account", func.coalesce(column("occurred_at"), column("received_at"))),  # 기간으로 센다 (0029)
        Index("memory_episodes_redacted", "account", "redacted_at", postgresql_where=text("redacted_at is not null")),
        _lower_bigm("memory_episodes_body_lower_bigm", "body"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    profile: Mapped[str] = mapped_column(PROFILE)
    key_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("memory_keys.id", ondelete="SET NULL"))
    agent: Mapped[str | None]
    tool: Mapped[str | None]  # 원문 줄의 tool과 같다 (0014)
    repo: Mapped[str | None]
    kind: Mapped[str]
    origin: Mapped[str | None]  # 누구 말에서 나왔나: user(직접 말함)·inferred(짐작)·automation(자동 지시). 비면 모름 (0012)
    body: Mapped[str]
    session_id: Mapped[str | None]
    source_line_uuids: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    idempotency_key: Mapped[str]
    content_hash: Mapped[str]
    occurred_at: Mapped[datetime | None]
    received_at: Mapped[datetime] = _now()
    redacted_at: Mapped[datetime | None]
    redaction_reason: Mapped[str | None]


class Run(Base):
    __tablename__ = "memory_runs"
    __table_args__ = (Index("memory_runs_one_running", "account", "profile", unique=True, postgresql_where=text("status = 'running'")),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    account: Mapped[str]
    profile: Mapped[str] = mapped_column(PROFILE)
    status: Mapped[str] = mapped_column(server_default=text("'running'"))
    kind: Mapped[str] = mapped_column(
        server_default=text("'dream'")
    )  # dream(노트 → 페이지) · review(페이지 돌아보기). 같은 칸에서 함께 돌지 않는다
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None]
    notes_read: Mapped[int] = mapped_column(server_default=text("0"))
    pages_changed: Mapped[int] = mapped_column(server_default=text("0"))
    cards_created: Mapped[int] = mapped_column(server_default=text("0"))
    summary: Mapped[str | None]
    error: Mapped[str | None]


class Card(Base):
    __tablename__ = "memory_cards"
    __table_args__ = (Index("memory_cards_pending", "account", "status", text("created_at DESC")),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    account: Mapped[str]
    profile: Mapped[str | None] = mapped_column(PROFILE)
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("memory_runs.id", ondelete="SET NULL"))
    kind: Mapped[str]
    title: Mapped[str]
    reason: Mapped[str]
    payload: Mapped[dict[str, Any]]
    base_version: Mapped[int | None]
    status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    created_at: Mapped[datetime] = _now()
    decided_at: Mapped[datetime | None]


class Page(Base):
    __tablename__ = "memory_pages"
    __table_args__ = (
        UniqueConstraint("account", "profile", "type", "slug", name="memory_pages_scope_slug", postgresql_nulls_not_distinct=True),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    profile: Mapped[str | None] = mapped_column(PROFILE)
    type: Mapped[str]
    slug: Mapped[str]
    repo: Mapped[str | None]
    title: Mapped[str]
    summary: Mapped[str]
    current: Mapped[str]
    status: Mapped[str] = mapped_column(server_default=text("'active'"))
    merged_into: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("memory_pages.id"))
    version: Mapped[int] = mapped_column(server_default=text("1"))
    pinned: Mapped[bool] = mapped_column(server_default=text("false"))  # 고정: 드림·카드가 건드리지 않는다
    reviewed_at: Mapped[datetime | None]  # 마지막으로 돌아본 때 (pages/review.py). 비었거나 updated_at보다 앞이면 돌아볼 페이지다
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()
    # 드림 요청 글의 목록에 보이는 이 페이지의 줄(종류·slug·제목·요약)이 마지막으로 바뀐 때. 본문만 고치면 그대로다.
    # DB 트리거가 적는다 (0033). 드림은 이 순서로 목록을 놓아 호출마다 앞부분이 같게 한다 (pages/dream.py)
    listed_at: Mapped[datetime] = _now()


class PageHistory(Base):
    __tablename__ = "memory_page_history"
    __table_args__ = (UniqueConstraint("page_id", "version"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    page_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("memory_pages.id", ondelete="CASCADE"))
    version: Mapped[int]
    change: Mapped[str]
    previous_current: Mapped[str | None]
    fact_changed_at: Mapped[datetime | None]
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("memory_runs.id", ondelete="SET NULL"))
    card_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("memory_cards.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _now()


class EpisodeMark(Base):
    """에피소드 처리 표시: used(페이지에 반영) · kept(일회성) · held(보류). 기본 키가 없는 표라 (episode_id, outcome, page_id)를 ORM 식별자로 쓴다."""

    __tablename__ = "memory_episode_marks"
    __table_args__ = (
        Index("memory_episode_marks_used", "episode_id", "page_id", unique=True, postgresql_where=text("page_id IS NOT NULL")),
        Index("memory_episode_marks_one", "episode_id", unique=True, postgresql_where=text("page_id IS NULL")),
        Index("memory_episode_marks_page", "page_id", postgresql_where=text("page_id IS NOT NULL")),
        Index("memory_episode_marks_held", "marked_at", postgresql_where=text("outcome = 'held'")),
    )
    episode_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("memory_episodes.id", ondelete="CASCADE"), primary_key=True)
    outcome: Mapped[str] = mapped_column(primary_key=True)
    page_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("memory_pages.id", ondelete="CASCADE"), primary_key=True)
    page_version: Mapped[int | None]
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("memory_runs.id", ondelete="SET NULL"))
    marked_at: Mapped[datetime] = _now()
    tries: Mapped[int] = mapped_column(server_default=text("1"))  # 보류한 횟수 (pages/dream.py의 HELD_LIMIT까지)
    reason: Mapped[str | None]  # 보류한 까닭 (pages/dream.py의 WHY_HELD), 일회성으로 둔 까닭 (pinned)
    about_page_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("memory_pages.id", ondelete="SET NULL"))  # 그 까닭이 된 페이지


class SessionExtract(Base):
    __tablename__ = "memory_session_extracts"
    account: Mapped[str] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(primary_key=True)
    profile: Mapped[str] = mapped_column(PROFILE)
    through_line_id: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    extracted_at: Mapped[datetime | None]


class Brief(Base):
    __tablename__ = "memory_briefs"
    __table_args__ = (UniqueConstraint("account", "scope", "version"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    scope: Mapped[str]  # 'shared'(모든 에이전트) 또는 에이전트 이름. 예전 행은 USER·MEMORY
    body: Mapped[str]
    version: Mapped[int]
    card_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("memory_cards.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime] = _now()


class ProfileLine(Base):
    """나 프로필(공용 브리프)의 줄 하나. 본문은 active 줄로 만들고, 나머지는 이력이다 (pages/profile_lines.py)."""

    __tablename__ = "memory_profile_lines"
    __table_args__ = (Index("memory_profile_lines_account", "account", "id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    section: Mapped[str]  # me · preference · correction
    body: Mapped[str]
    origin: Mapped[str]  # user(직접 말함) · inferred(짐작)
    status: Mapped[str]  # candidate(후보) · active(올라감) · demoted(내려감) · replaced(바뀜) · removed(사람이 지움)
    # 이 줄을 대신한 줄. 이 줄이 아직 active면 대신하려고 기다리는 후보다
    replaced_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("memory_profile_lines.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _now()
    evidence_at: Mapped[datetime] = _now()  # 마지막 근거 때. 사람이 고치거나 지웠으면 그때


class ProfileEvidence(Base):
    """프로필 줄의 근거 노트."""

    __tablename__ = "memory_profile_evidence"
    __table_args__ = (Index("memory_profile_evidence_episode", "episode_id"),)
    line_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("memory_profile_lines.id", ondelete="CASCADE"), primary_key=True)
    episode_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("memory_episodes.id", ondelete="CASCADE"), primary_key=True)


class BriefAgent(Base):
    """An agent that has fetched its brief: it gets its own brief scope."""

    __tablename__ = "memory_brief_agents"
    account: Mapped[str] = mapped_column(primary_key=True)
    agent: Mapped[str] = mapped_column(primary_key=True)
    first_seen: Mapped[datetime] = _now()
    last_seen: Mapped[datetime] = _now()


class Standup(Base):
    """하루 스탠드업 한 판: body = {"yesterday": [...], "today": [...], "blockers": [...]} (항목은 standup/schemas.py)."""

    __tablename__ = "memory_standups"
    __table_args__ = (UniqueConstraint("account", "profile", "day", name="memory_standups_day", postgresql_nulls_not_distinct=True),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    profile: Mapped[str | None] = mapped_column(PROFILE)
    day: Mapped[date] = mapped_column(Date)
    body: Mapped[dict[str, Any]]
    episodes_read: Mapped[int] = mapped_column(server_default=text("0"))
    model: Mapped[str | None]
    generated_at: Mapped[datetime] = _now()
    edited_at: Mapped[datetime | None]


class Worklog(Base):
    """대화 원문을 AI가 읽어 정리한 하루(day) 또는 주(week) 한 판. 칸마다 따로 만든다 (worklog/)."""

    __tablename__ = "memory_worklogs"
    __table_args__ = (UniqueConstraint("account", "profile", "span", "day", name="memory_worklogs_day"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    profile: Mapped[str] = mapped_column(PROFILE)
    span: Mapped[str]  # day · week
    day: Mapped[date] = mapped_column(Date)  # 그날. 주는 월요일
    read: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'"))  # 대화 id → 읽은 마지막 줄 id. 주는 비어 있다
    pieces: Mapped[list[dict[str, Any]]] = mapped_column(JSONB(), server_default=text("'[]'"))  # 대화별 조각. 주는 비어 있다
    # 한 일과 요약. 아직이거나 비웠으면 NULL이다 (JSON의 null로 적지 않는다)
    body: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    stale: Mapped[bool] = mapped_column(server_default=text("true"))  # body가 지금의 조각(주는 지금의 하루들)으로 만든 것이 아니다
    model: Mapped[str | None]
    generated_at: Mapped[datetime | None]  # body를 쓴 때


class WorklogSince(Base):
    """설치에 한 줄(id=1). 한 일 정리를 켠 때이고, 그 전의 날은 저절로 정리하지 않는다."""

    __tablename__ = "memory_worklog_since"
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, server_default=text("1"))
    since: Mapped[datetime] = _now()


class Chunk(Base):
    __tablename__ = "memory_chunks"
    __table_args__ = (
        UniqueConstraint("source_type", "source_id", "chunk_index"),
        Index("memory_chunks_scope", "account", "profile", "source_type"),
        Index("memory_chunks_embedding", "embedding", postgresql_using="hnsw", postgresql_ops={"embedding": "vector_cosine_ops"}),
        _lower_bigm("memory_chunks_lower_bigm", "text"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    profile: Mapped[str | None] = mapped_column(PROFILE)
    source_type: Mapped[str]
    source_id: Mapped[int] = mapped_column(BigInteger)
    chunk_index: Mapped[int]
    text: Mapped[str]
    content_hash: Mapped[str]
    embedding: Mapped[Any] = mapped_column(VECTOR(EMBED_DIM))
    embed_model: Mapped[str]
    # 검색용 모델을 바꾸는 동안만 찬다 (ai/reindex.py)
    embedding_next: Mapped[Any | None] = mapped_column(VECTOR(EMBED_DIM))
    embed_model_next: Mapped[str | None]
    agent: Mapped[str | None]
    repo: Mapped[str | None]
    occurred_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = _now()


class Job(Base):
    __tablename__ = "memory_jobs"
    __table_args__ = (
        Index("memory_jobs_dedupe", "dedupe_key", unique=True, postgresql_where=text("status = 'queued'")),
        Index("memory_jobs_ready", "run_after", postgresql_where=text("status = 'queued'")),
        Index("memory_jobs_lease", "locked_at", postgresql_where=text("status = 'running'")),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    kind: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'"))
    dedupe_key: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default=text("'queued'"))
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(server_default=text("5"))
    run_after: Mapped[datetime] = _now()
    locked_at: Mapped[datetime | None]
    locked_by: Mapped[str | None]
    last_error: Mapped[str | None]  # 기억 내용이 섞일 수 있다. 화면에는 failure만 보낸다
    failure: Mapped[
        str | None
    ]  # 실패한 까닭의 종류 (no_credit · key_refused · rate_limited · unreachable · other). 0021 전 작업은 비어 있다
    result: Mapped[dict[str, Any] | None]  # 성공한 작업이 한 일 (worker/runner.py). 실패한 작업과 0010 전 작업은 비어 있다
    created_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None]


class WorkerSignal(Base):
    """작업자마다 한 줄: 마지막으로 살아 있다고 알린 때 (worker/presence.py). 점검(admin/checks.py)이 읽는다."""

    __tablename__ = "memory_workers"
    worker_id: Mapped[str] = mapped_column(primary_key=True)
    seen_at: Mapped[datetime] = _now()


class UsageRow(Base):
    __tablename__ = "memory_usage"
    __table_args__ = (
        Index("memory_usage_day", "created_at", "provider", "model"),
        Index("memory_usage_purpose", "account", "purpose", "created_at"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str | None]
    profile: Mapped[str | None]
    provider: Mapped[str]
    model: Mapped[str]
    purpose: Mapped[str]
    input_tokens: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    output_tokens: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    # input_tokens 가운데 회사의 캐시에서 읽은 몫과 캐시에 쓴 몫. 값이 달라 따로 센다 (providers/prices.py)
    cache_read_tokens: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    cache_write_tokens: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    rate_limited: Mapped[bool] = mapped_column(server_default=text("false"))
    latency_ms: Mapped[int | None]
    job_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("memory_jobs.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _now()


class Recall(Base):
    """찾기 한 번에 한 줄 (search/log.py). 찾은 말과 찾은 기억은 적지 않는다."""

    __tablename__ = "memory_recalls"
    __table_args__ = (Index("memory_recalls_account", "account", "created_at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account: Mapped[str]
    profile: Mapped[str] = mapped_column(PROFILE)
    agent: Mapped[str | None]
    tool: Mapped[str | None]
    auto: Mapped[bool]  # 플러그인이 말마다 저절로 찾음 (요청의 min_score > 0)
    hits: Mapped[int] = mapped_column(SmallInteger)  # 준 결과 수
    took_ms: Mapped[int]
    created_at: Mapped[datetime] = _now()


class AiSettings(Base):
    """설치에 한 줄(id=1). 빈 칸은 환경 변수 값을 쓴다 (ai/config.py)."""

    __tablename__ = "memory_ai_settings"
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, server_default=text("1"))
    llm_provider: Mapped[str | None]
    extract_model: Mapped[str | None]
    dream_provider: Mapped[str | None]  # 비면 llm_provider를 같이 쓴다
    dream_model: Mapped[str | None]
    embed_provider: Mapped[str | None]
    embed_model: Mapped[str | None]
    next_embed_provider: Mapped[str | None]
    next_embed_model: Mapped[str | None]
    version: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))


class AiKey(Base):
    """AI 회사 키. sealed는 암호화한 값 (ai/crypto.py), hint는 끝 4자리."""

    __tablename__ = "memory_ai_keys"
    provider: Mapped[str] = mapped_column(primary_key=True)
    sealed: Mapped[str]
    hint: Mapped[str]
    updated_at: Mapped[datetime] = _now()


class AiRefusal(Base):
    """회사마다 마지막으로 거절당한 때와 까닭 (ai/status.py). 답을 받은 때는 memory_usage에 있다."""

    __tablename__ = "memory_ai_refusals"
    provider: Mapped[str] = mapped_column(primary_key=True)
    reason: Mapped[str]
    refused_at: Mapped[datetime] = _now()


def to_dict(obj: Base) -> dict[str, Any]:
    """모델 인스턴스 → dict (API 응답용)."""
    return {c.key: getattr(obj, c.key) for c in obj.__table__.columns}
