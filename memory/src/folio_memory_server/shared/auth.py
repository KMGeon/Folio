"""누가 불렀나. server는 서비스 키로 부른다.

memory 키(memory_keys)와 관리자 키(MEMORY_ADMIN_KEY)는 memory를 따로 띄울 때와 시험에 쓴다. 키 원문은 저장하지 않고 sha256만 둔다."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import func, insert, update
from sqlalchemy.orm import Session

from folio_memory_server.config import PROFILE_RE, Settings
from folio_memory_server.db.models import Key
from folio_memory_server.db.pool import Database


@dataclass(frozen=True)
class Principal:
    account: str
    key_id: str | None
    profile: str | None  # 잠금 profile
    reads_shared: bool
    inject_briefs: bool
    agent: str | None
    admin: bool = False
    token_id: str | None = None  # 서비스 방식: server 토큰 id (기록용, memory_keys와 무관)

    def tags(self, tool: str | None) -> tuple[str | None, str | None]:
        """꼬리표 (agent, tool). agent는 server가 정한 에이전트 이름, tool은 본문의 agent(도구 이름). 에이전트 이름이 없으면 도구 이름이 agent도 된다."""
        tool = (tool or "").strip() or None
        return self.agent or tool, tool


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_key() -> str:
    return "fm_" + secrets.token_urlsafe(32)


def create_key(
    s: Session,
    account: str,
    name: str,
    profile: str | None = None,
    reads_shared: bool = False,
    inject_briefs: bool = False,
    agent: str | None = None,
) -> tuple[str, str]:
    raw = new_key()
    kid = s.scalar(
        insert(Key)
        .values(
            account=account,
            name=name,
            prefix=raw[:8],
            key_hash=hash_key(raw),
            profile=profile,
            reads_shared=reads_shared,
            inject_briefs=inject_briefs,
            agent=agent,
        )
        .returning(Key.id)
    )
    return str(kid), raw


def authenticate(db: Database, settings: Settings, raw: str | None) -> Principal | None:
    if not raw:
        return None
    if settings.admin_key and hmac.compare_digest(raw.encode(), settings.admin_key.get_secret_value().encode()):
        return Principal(settings.default_account, None, None, True, True, None, admin=True)
    with db.tx() as s:
        key = s.scalar(
            update(Key).where(Key.key_hash == hash_key(raw), Key.revoked_at.is_(None)).values(last_used_at=func.now()).returning(Key)
        )
        if key is None:
            return None
        return Principal(key.account, str(key.id), key.profile, key.reads_shared, key.inject_briefs, key.agent)


class ServiceAuthError(ValueError):
    """서비스 키 방식 요청이 잘못됨 (키 틀림·계정 없음·형식 틀림)."""


def _flag(v: str | None) -> bool:
    return (v or "").strip() == "1"


def authenticate_service(settings: Settings, service_key: str, headers: Mapping[str, str]) -> Principal:
    """X-Folio-Service-Key가 맞을 때만 X-Folio-* 머리글을 믿는다 (CONTRACTS §2). headers는 소문자 키로 읽는 Mapping."""
    expected = settings.service_key
    if not expected or not hmac.compare_digest(service_key.encode(), expected.get_secret_value().encode()):
        raise ServiceAuthError("invalid service key")
    account = (headers.get("x-folio-account") or "").strip()
    if not account:
        raise ServiceAuthError("missing X-Folio-Account")
    lock = (headers.get("x-folio-profile-lock") or "").strip() or None
    if lock and not PROFILE_RE.match(lock):
        raise ServiceAuthError("invalid X-Folio-Profile-Lock")
    return Principal(
        account=account,
        key_id=None,
        profile=lock,
        reads_shared=_flag(headers.get("x-folio-reads-shared")),
        inject_briefs=_flag(headers.get("x-folio-inject-briefs")),
        agent=(headers.get("x-folio-agent") or "").strip() or None,
        admin=_flag(headers.get("x-folio-admin")),
        token_id=(headers.get("x-folio-key-id") or "").strip() or None,
    )
