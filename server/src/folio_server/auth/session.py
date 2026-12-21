"""Browser sessions: the `folio_session` cookie (CONTRACTS 5장).

The cookie is 32 random bytes (url-safe base64); the database keeps only its sha256.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from folio_server.auth import repo
from folio_server.auth.principal import Principal
from folio_server.auth.rbac import ROLE_PERMISSIONS
from folio_server.auth.token_auth import AuthError
from folio_server.db.engine import Database
from folio_server.shared.errors import StoreUnavailable

COOKIE = "folio_session"
TOUCH_EVERY = timedelta(minutes=10)


def session_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


class SessionAuthenticator:
    def __init__(self, db: Database, days: int):
        self._db = db
        self.lifetime = timedelta(days=days)

    async def create(self, account_id: str) -> str:
        raw = secrets.token_urlsafe(32)
        async with self._db.tx() as s:
            await repo.create_session(s, account_id, session_hash(raw), _now() + self.lifetime)
        return raw

    async def destroy(self, raw: str | None) -> None:
        if not raw:
            return
        async with self._db.tx() as s:
            await repo.delete_session(s, session_hash(raw))

    async def authenticate(self, raw: str | None) -> Principal:
        raw = (raw or "").strip()
        if not raw:
            raise AuthError(401, "로그인이 필요합니다")
        token_hash = session_hash(raw)
        now = _now()
        try:
            async with self._db.tx() as s:
                found = await repo.find_session(s, token_hash, now)
                if found is not None and now - found.last_seen_at >= TOUCH_EVERY:
                    await repo.touch_session(s, token_hash, now)
        except StoreUnavailable:
            raise AuthError(503, "인증 서버에 연결할 수 없습니다", {"Retry-After": "30"}) from None
        if found is None:
            raise AuthError(401, "로그인이 필요합니다")
        if found.role not in ROLE_PERMISSIONS:
            raise AuthError(403, "알 수 없는 계정 역할")
        return Principal(
            account_id=found.account_id,
            handle=found.handle,
            role=found.role,  # pyright: ignore[reportArgumentType]
            via="session",
            memory_account=found.memory_account,
            email=found.email,
            picture_url=found.picture_url,
        )
