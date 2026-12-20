import logging

import pytest

from folio_server.auth import repo as real_repo
from folio_server.auth import token_auth as token_auth_module
from folio_server.auth.token_auth import AuthError, TokenAuthenticator, extract_token
from folio_server.auth.tokens import hash_token
from folio_server.shared.errors import StoreUnavailable


class FakeClock:
    """Callable clock; tests move it with advance()."""

    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Spy:
    """Stands between the authenticator and the real token queries: counts them, or plays an outage."""

    def __init__(self):
        self.find_calls = 0
        self.touch_calls: list[str] = []
        self.down = False
        self.touch_fails = False

    async def find_token(self, s, token_hash):
        self.find_calls += 1
        if self.down:
            raise StoreUnavailable("down")
        return await real_repo.find_token(s, token_hash)

    async def touch_token(self, s, token_id):
        self.touch_calls.append(token_id)
        if self.touch_fails:
            raise StoreUnavailable("down")
        await real_repo.touch_token(s, token_id)


@pytest.fixture
def store(monkeypatch):
    spy = Spy()
    monkeypatch.setattr(token_auth_module, "repo", spy)
    return spy


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def owner(make):
    return make.account("mugeon", "admin")


@pytest.fixture
def T(make, owner):
    return make.token(owner, agent="claude-code", profile="work", reads_shared=False)


@pytest.fixture
def tid(sql, T):
    return str(sql.execute("select id from app.api_tokens where token_hash = %s", (hash_token(T),)).fetchone()[0])


@pytest.fixture
async def auth(app, store, clock):
    a = TokenAuthenticator(app.state.db, 300, clock=clock)
    yield a
    await a.drain()


def revoke(sql, raw):
    sql.execute("update app.api_tokens set revoked_at = now() where token_hash = %s", (hash_token(raw),))


def unrevoke(sql, raw):
    sql.execute("update app.api_tokens set revoked_at = null where token_hash = %s", (hash_token(raw),))


async def status_of(auth, raw) -> AuthError:
    with pytest.raises(AuthError) as e:
        await auth.authenticate(raw)
    return e.value


UNKNOWN = "folio_" + "u" * 43


@pytest.mark.parametrize("raw", [None, "", "   "])
async def test_missing_token_401(auth, raw):
    assert (await status_of(auth, raw)).status == 401


async def test_unknown_token_401(auth):
    err = await status_of(auth, UNKNOWN)
    assert err.status == 401 and err.detail == "유효하지 않은 토큰"


async def test_unknown_token_not_cached_as_valid(auth, store, clock, sql, T):
    revoke(sql, T)
    await status_of(auth, T)
    clock.advance(31)
    unrevoke(sql, T)
    assert (await auth.authenticate(T)).handle == "mugeon"
    assert store.find_calls == 2


async def test_revoked_token_401(auth, sql, T):
    revoke(sql, T)
    assert (await status_of(auth, T)).status == 401


async def test_valid_token_returns_principal(auth, owner, tid, T):
    p = await auth.authenticate(T)
    assert (p.handle, p.role, p.via) == ("mugeon", "admin", "token")
    assert (p.account_id, p.token_id) == (owner, tid)
    # What the memory gateway sends on (CONTRACTS 2장).
    assert (p.memory_account, p.agent, p.profile, p.reads_shared, p.inject_briefs) == ("mugeon", "claude-code", "work", False, True)


async def test_token_hash_is_the_old_supabase_scheme(auth, sql, owner):
    """A row moved from Supabase keeps its sha256 hex hash: the same raw token still works."""
    import hashlib

    raw = "folio_" + "M" * 43
    sql.execute(
        "insert into app.api_tokens (account_id, name, prefix, token_hash) values (%s, 'old', 'folio_MMMM', %s)",
        (owner, hashlib.sha256(raw.encode()).hexdigest()),
    )
    assert (await auth.authenticate(raw)).handle == "mugeon"


async def test_cache_hit_skips_store_within_ttl(auth, store, clock, T):
    await auth.authenticate(T)
    clock.advance(299)
    await auth.authenticate(T)
    assert store.find_calls == 1


async def test_cache_expires_after_ttl(auth, store, clock, T):
    await auth.authenticate(T)
    clock.advance(301)
    await auth.authenticate(T)
    assert store.find_calls == 2


async def test_store_down_cached_token_passes_within_ttl(auth, store, clock, T):
    await auth.authenticate(T)
    store.down = True
    clock.advance(100)
    assert (await auth.authenticate(T)).handle == "mugeon"
    assert store.find_calls == 1


async def test_store_down_after_ttl_503_with_retry_after(auth, store, clock, T):
    await auth.authenticate(T)
    store.down = True
    clock.advance(301)
    err = await status_of(auth, T)
    assert err.status == 503 and err.headers["Retry-After"] == "30"
    assert err.detail == "인증 서버에 연결할 수 없습니다"


async def test_store_down_unknown_token_503(auth, store, T):
    store.down = True
    assert (await status_of(auth, T)).status == 503


async def test_revoked_lookup_after_ttl_drops_cache(auth, store, clock, sql, T):
    await auth.authenticate(T)
    clock.advance(301)
    revoke(sql, T)
    assert (await status_of(auth, T)).status == 401
    clock.advance(31)  # negative entry expired; the revoked entry is not served from cache
    store.down = True
    assert (await status_of(auth, T)).status == 503


async def test_revoke_then_evict_rejects_immediately(auth, store, sql, T):
    await auth.authenticate(T)
    revoke(sql, T)
    auth.evict(hash_token(T))
    assert (await status_of(auth, T)).status == 401


async def test_expired_entries_swept_on_insert(auth, clock, make, owner, T):
    other = make.token(owner, name="second")
    await auth.authenticate(T)
    clock.advance(301)
    await auth.authenticate(other)
    assert list(auth._cache) == [hash_token(other)]


async def test_token_with_trailing_newline_matches(auth, T):
    assert (await auth.authenticate(T + "\n")).handle == "mugeon"


def test_extract_prefers_x_api_key_over_authorization():
    h = {"x-api-key": " abc \n", "authorization": "Bearer other"}
    assert extract_token(h) == "abc"


def test_extract_bearer_case_insensitive_scheme():
    assert extract_token({"authorization": "bearer xyz"}) == "xyz"
    assert extract_token({"Authorization": "BEARER  xyz "}) == "xyz"


def test_extract_none_cases():
    assert extract_token({}) is None
    assert extract_token({"x-api-key": "  "}) is None
    assert extract_token({"authorization": "Basic abc"}) is None
    assert extract_token({"authorization": "Bearer "}) is None


async def test_touch_called_once_per_60s(auth, store, clock, tid, T):
    await auth.authenticate(T)
    await auth.drain()
    clock.advance(30)
    await auth.authenticate(T)
    await auth.drain()
    assert store.touch_calls == [tid]
    clock.advance(31)
    await auth.authenticate(T)
    await auth.drain()
    assert store.touch_calls == [tid, tid]


async def test_touch_failure_is_ignored(auth, store, caplog, tid, T):
    store.touch_fails = True
    await auth.authenticate(T)
    await auth.drain()
    assert store.touch_calls == [tid]
    assert not auth._background


async def test_raw_token_never_logged(auth, store, caplog, T):
    store.touch_fails = True
    with caplog.at_level(logging.DEBUG):
        await auth.authenticate(T)
        await status_of(auth, "folio_" + "z" * 43)
        await auth.drain()
    assert T not in caplog.text
    assert "z" * 43 not in caplog.text


async def test_agent_principal_maps_auth_error_to_http(client, auth, store, T):
    from fastapi import Depends

    from folio_server.auth.deps import agent_principal

    @client.app.get("/_whoami")
    async def whoami(p=Depends(agent_principal)):
        return {"handle": p.handle}

    client.app.state.token_auth = auth
    ok = await client.get("/_whoami", headers={"Authorization": f"Bearer {T}"})
    assert ok.status_code == 200 and ok.json() == {"handle": "mugeon"}
    assert (await client.get("/_whoami")).status_code == 401
    store.down = True
    down = await client.get("/_whoami", headers={"X-API-Key": "folio_" + "q" * 43})
    assert down.status_code == 503 and down.headers["retry-after"] == "30"


async def test_negative_cache_skips_store_within_30s(auth, store, clock):
    T = UNKNOWN
    await status_of(auth, T)
    clock.advance(29)
    err = await status_of(auth, T)
    assert err.status == 401 and err.detail == "유효하지 않은 토큰"
    assert store.find_calls == 1


async def test_negative_cache_expires_after_30s(auth, store, clock):
    T = UNKNOWN
    await status_of(auth, T)
    clock.advance(31)
    await status_of(auth, T)
    assert store.find_calls == 2


async def test_revoked_token_is_negative_cached(auth, store, clock, sql, T):
    revoke(sql, T)
    await status_of(auth, T)
    clock.advance(5)
    await status_of(auth, T)
    assert store.find_calls == 1


async def test_forget_negative_allows_immediate_lookup(auth, store, sql, T):
    revoke(sql, T)
    await status_of(auth, T)
    unrevoke(sql, T)  # as when a token is just made: its hash may have been looked up before
    auth.forget_negative(hash_token(T))
    assert (await auth.authenticate(T)).handle == "mugeon"
    assert store.find_calls == 2


async def test_negative_cache_bounded_to_1000_drops_oldest(auth, store, clock):
    first = "folio_" + "0" * 43
    await status_of(auth, first)
    for i in range(1, 1001):
        clock.advance(0.001)
        await status_of(auth, f"folio_{i:043d}")
    assert len(auth._negative) == 1000
    calls = store.find_calls
    await status_of(auth, first)  # oldest was dropped: store is asked again
    assert store.find_calls == calls + 1
    assert len(auth._negative) == 1000
