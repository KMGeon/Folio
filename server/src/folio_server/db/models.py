"""schema app 의 표 정의 (SQLAlchemy 2.0). 쿼리는 이 클래스로 쓴다.

검사 규칙(check)·부분 색인 같은 세부는 마이그레이션 SQL(db/alembic/versions/*.sql)이 맡는다. 여기는 모양만.
옛 Supabase 표(legacy-supabase/migrations)를 옮긴 것이고, id·해시는 그대로 이어 쓴다.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, MetaData, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "app"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)
    type_annotation_map = {
        str: Text(),
        int: Integer(),
        bool: Boolean(),
        datetime: DateTime(timezone=True),
        date: Date(),
        uuid.UUID: UUID(as_uuid=True),
        dict[str, Any]: JSONB(),
        list[Any]: JSONB(),
        list[str]: ARRAY(Text()),
    }


def _uuid_pk() -> Any:
    return mapped_column(primary_key=True, server_default=func.gen_random_uuid())


def _now() -> Any:
    return mapped_column(server_default=func.now())


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[uuid.UUID] = _uuid_pk()
    handle: Mapped[str] = mapped_column(unique=True)
    role: Mapped[str] = mapped_column(server_default="member")
    google_sub: Mapped[str | None] = mapped_column(unique=True)
    email: Mapped[str | None]
    # Google 프로필 사진 주소. 로그인할 때마다 새로 적는다.
    picture_url: Mapped[str | None]
    memory_account: Mapped[str]
    # Argon2id 해시 (auth/passwords.py). Google 로만 로그인하는 계정은 비어 있다.
    password_hash: Mapped[str | None]
    # 정지한 계정: 로그인도 토큰도 받지 않는다.
    disabled_at: Mapped[datetime | None]
    # 옛 Supabase auth.users id. 이전 때 짝을 맞추는 데만 쓴다.
    legacy_auth_user_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = _now()


class ApiToken(Base):
    __tablename__ = "api_tokens"
    id: Mapped[uuid.UUID] = _uuid_pk()
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    agent: Mapped[str | None]
    prefix: Mapped[str]
    token_hash: Mapped[str] = mapped_column(unique=True)
    scopes: Mapped[list[str]] = mapped_column(server_default="{memory}")
    # memory 키와 같은 뜻 (memory domain/auth.py): 잠근 profile, 공유 profile 읽기, 브리프 넣기.
    profile: Mapped[str | None]
    reads_shared: Mapped[bool] = mapped_column(server_default="true")
    inject_briefs: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = _now()
    last_used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class Agent(Base):
    """계정 안에서 이름으로 구별되는 일하는 이. 이름이 우편함 주소이자 브리프 칸 이름이다. 행은 지우지 않고 끄기만 한다."""

    __tablename__ = "agents"
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str] = mapped_column(primary_key=True)
    # 마지막으로 밝힌 도구 (머리글 X-Agent-Tool).
    tool: Mapped[str | None]
    created_at: Mapped[datetime] = _now()
    last_seen_at: Mapped[datetime | None]
    last_token_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("api_tokens.id", ondelete="SET NULL"))
    # 꺼 둔 때. 비어 있으면 켜져 있다.
    retired_at: Mapped[datetime | None]


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime]
    last_seen_at: Mapped[datetime] = _now()


class LoginState(Base):
    """Google 로그인 한 번의 state·PKCE verifier. 콜백에서 한 번 쓰고 지운다."""

    __tablename__ = "login_states"
    state_hash: Mapped[str] = mapped_column(primary_key=True)
    verifier: Mapped[str]
    nonce: Mapped[str]
    next_path: Mapped[str]
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime]


class LoginAttempt(Base):
    """비밀번호를 틀린 횟수. key 는 아이디나 IP 의 sha256 (auth/throttle.py)."""

    __tablename__ = "login_attempts"
    key: Mapped[str] = mapped_column(primary_key=True)
    failures: Mapped[int]
    last_at: Mapped[datetime] = _now()
    blocked_until: Mapped[datetime | None]


class JobRun(Base):
    __tablename__ = "job_runs"
    id: Mapped[uuid.UUID] = _uuid_pk()
    job: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="running")
    scheduled_for: Mapped[datetime | None]
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None]
    host: Mapped[str | None]
    attempts: Mapped[int] = mapped_column(server_default="1")
    exit_code: Mapped[int | None]
    summary: Mapped[str | None]
    error: Mapped[str | None]


class JobState(Base):
    __tablename__ = "job_states"
    job: Mapped[str] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(server_default="ok")
    state_since: Mapped[datetime] = _now()
    notified_state: Mapped[str] = mapped_column(server_default="ok")
    detail: Mapped[str | None]
    judged_until: Mapped[datetime] = _now()


class JobHost(Base):
    __tablename__ = "job_hosts"
    host: Mapped[str] = mapped_column(primary_key=True)
    first_seen_at: Mapped[datetime | None]
    last_seen_at: Mapped[datetime | None]
    busy: Mapped[list[str]] = mapped_column(server_default="{}")
    version: Mapped[int | None]
    manifest: Mapped[str | None]
    state: Mapped[str] = mapped_column(server_default="ok")
    state_since: Mapped[datetime] = _now()
    notified_state: Mapped[str] = mapped_column(server_default="ok")
    detail: Mapped[str | None]


class InboxMessage(Base):
    __tablename__ = "inbox_messages"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    from_agent: Mapped[str]
    to_agent: Mapped[str]
    body: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    created_at: Mapped[datetime] = _now()
    read_at: Mapped[datetime | None]
    read_via: Mapped[str | None]


class InboxWebhook(Base):
    __tablename__ = "inbox_webhooks"
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    agent: Mapped[str] = mapped_column(primary_key=True)
    url: Mapped[str]
    secret: Mapped[str]
    created_at: Mapped[datetime] = _now()
    last_status: Mapped[int | None]
    last_delivered_at: Mapped[datetime | None]


class InboxAgentProfile(Base):
    __tablename__ = "inbox_agent_profiles"
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    agent: Mapped[str] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(server_default="")
    receives: Mapped[str | None]
    updated_at: Mapped[datetime] = _now()
    updated_by: Mapped[str]
    # 에이전트가 스스로 보고한 판과 점검 결과 (PUT /mcp/inbox/me).
    version: Mapped[str | None]
    handoff_version: Mapped[int | None]
    checked_at: Mapped[datetime | None]
    check_ok: Mapped[bool | None]
    check_detail: Mapped[str | None]


class InboxRelease(Base):
    """계정마다 한 줄: 에이전트들이 맞춰야 할 플러그인 판과 안내문 판 (웹의 [모두 업데이트])."""

    __tablename__ = "inbox_release"
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    plugin_version: Mapped[str]
    handoff_version: Mapped[int]
    released_at: Mapped[datetime] = _now()
    released_by: Mapped[str]


class Mem0Event(Base):
    """One add through the mem0 compatibility layer (mem0_compat), so its event id can be polled."""

    __tablename__ = "mem0_events"
    id: Mapped[uuid.UUID] = _uuid_pk()
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    token_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("api_tokens.id", ondelete="SET NULL"))
    result: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    created_at: Mapped[datetime] = _now()


class Mem0CompatCall(Base):
    """How often each mem0-compatible route is still called, per day and agent."""

    __tablename__ = "mem0_compat_calls"
    day: Mapped[date] = mapped_column(primary_key=True)
    route: Mapped[str] = mapped_column(primary_key=True)
    agent: Mapped[str] = mapped_column(primary_key=True)
    calls: Mapped[int] = mapped_column(server_default="0")
    last_at: Mapped[datetime] = _now()
