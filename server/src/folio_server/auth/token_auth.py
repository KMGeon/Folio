import asyncio
import logging
import time
from collections.abc import Callable, Mapping

from folio_server.auth import repo
from folio_server.auth.principal import Principal
from folio_server.auth.rbac import ROLE_PERMISSIONS
from folio_server.auth.tokens import hash_token
from folio_server.db.engine import Database
from folio_server.shared.errors import StoreUnavailable

logger = logging.getLogger(__name__)

TOUCH_INTERVAL = 60.0
RETRY_AFTER_SECONDS = "30"
NEGATIVE_TTL = 30.0
NEGATIVE_MAX = 1000


class AuthError(Exception):
    def __init__(self, status: int, detail: str, headers: dict[str, str] | None = None):
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.headers = headers or {}


def extract_token(headers: Mapping[str, str]) -> str | None:
    """X-API-Key wins; otherwise `Authorization: Bearer <value>`. Blank is None."""
    lowered = {k.lower(): v for k, v in headers.items()}
    key = (lowered.get("x-api-key") or "").strip()
    if key:
        return key
    scheme, _, value = (lowered.get("authorization") or "").strip().partition(" ")
    if scheme.lower() == "bearer":
        return value.strip() or None
    return None


class TokenAuthenticator:
    def __init__(
        self,
        db: Database,
        ttl: int,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._db = db
        self._ttl = ttl
        self._clock = clock
        self._cache: dict[str, tuple[Principal, float]] = {}
        self._last_touch: dict[str, float] = {}
        self._negative: dict[str, float] = {}  # token hash -> time seen unknown/revoked
        self._background: set[asyncio.Task] = set()

    async def drain(self) -> None:
        """Waits for the last_used_at writes still in flight (tests, shutdown)."""
        if self._background:
            await asyncio.gather(*self._background, return_exceptions=True)

    def evict(self, token_hash: str) -> None:
        self._cache.pop(token_hash, None)
        self._last_touch.pop(token_hash, None)

    def clear_permissions(self) -> None:
        self._cache.clear()
        self._negative.clear()  # an account put back in use must not wait

    def forget_negative(self, token_hash: str) -> None:
        self._negative.pop(token_hash, None)

    def _remember_negative(self, token_hash: str, now: float) -> None:
        self._negative.pop(token_hash, None)  # re-insert at the newest position
        self._negative[token_hash] = now
        while len(self._negative) > NEGATIVE_MAX:
            del self._negative[next(iter(self._negative))]

    async def authenticate(self, raw: str | None) -> Principal:
        raw = (raw or "").strip()
        if not raw:
            raise AuthError(401, "토큰이 필요합니다")
        token_hash = hash_token(raw)

        now = self._clock()
        cached = self._cache.get(token_hash)
        if cached and now - cached[1] < self._ttl:
            self._maybe_touch(token_hash, cached[0], now)
            return cached[0]

        seen = self._negative.get(token_hash)
        if seen is not None:
            if now - seen < NEGATIVE_TTL:
                raise AuthError(401, "유효하지 않은 토큰")
            del self._negative[token_hash]

        try:
            async with self._db.tx() as s:
                found = await repo.find_token(s, token_hash)
        except StoreUnavailable:
            # Expired cache entries are deliberately not used during an outage.
            raise AuthError(
                503,
                "인증 서버에 연결할 수 없습니다",
                {"Retry-After": RETRY_AFTER_SECONDS},
            ) from None
        if found is None or found.revoked_at:
            self.evict(token_hash)
            self._remember_negative(token_hash, self._clock())
            raise AuthError(401, "유효하지 않은 토큰")

        if found.role not in ROLE_PERMISSIONS:
            raise AuthError(403, "알 수 없는 계정 역할")
        principal = Principal(
            account_id=found.account_id,
            handle=found.handle,
            role=found.role,  # pyright: ignore[reportArgumentType]  # checked against ROLE_PERMISSIONS above
            via="token",
            token_id=found.id,
            scopes=frozenset(found.scopes),
            agent=found.agent,
            memory_account=found.memory_account,
            email=found.email,
            profile=found.profile,
            reads_shared=found.reads_shared,
            inject_briefs=found.inject_briefs,
        )
        now = self._clock()
        self._sweep(now)
        self._cache[token_hash] = (principal, now)
        self._maybe_touch(token_hash, principal, now)
        return principal

    def _sweep(self, now: float) -> None:
        for h in [h for h, (_, at) in self._cache.items() if now - at >= self._ttl]:
            del self._cache[h]
        for h in [h for h, at in self._last_touch.items() if now - at >= TOUCH_INTERVAL]:
            del self._last_touch[h]

    def _maybe_touch(self, token_hash: str, principal: Principal, now: float) -> None:
        if principal.token_id is None:
            return
        last = self._last_touch.get(token_hash)
        if last is not None and now - last < TOUCH_INTERVAL:
            return
        self._last_touch[token_hash] = now
        task = asyncio.create_task(self._touch(principal.token_id))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _touch(self, token_id: str) -> None:
        try:
            async with self._db.tx() as s:
                await repo.touch_token(s, token_id)
        except Exception:  # last_used_at is best effort
            logger.debug("touch_token_failed")
