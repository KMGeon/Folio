import re

import pytest
import respx
from tests.conftest import PUBLIC

from folio_server.auth.tokens import hash_token

UNAVAILABLE = {"detail": "저장소에 연결할 수 없습니다"}
BRIEF = "http://memory.test/api/memory/brief"


@pytest.fixture
async def alice(make):
    account = make.account("alice", "member")
    return account, await make.login(account)


@pytest.fixture
def h(alice):
    return alice[1]


async def create(client, h, **body):
    body.setdefault("name", "claude")
    return await client.post("/api/tokens", json=body, headers=h)


async def test_create_returns_raw_token_once_and_stores_only_hash(client, h, alice, sql):
    r = await create(client, h, name="  laptop  ", agent="  claude-code ")
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {
        "id",
        "name",
        "agent",
        "prefix",
        "created_at",
        "last_used_at",
        "scopes",
        "profile",
        "reads_shared",
        "inject_briefs",
        "token",
    }
    assert body["scopes"] == ["memory"]
    assert (body["name"], body["agent"]) == ("laptop", "claude-code")
    assert (body["profile"], body["reads_shared"], body["inject_briefs"]) == (None, True, True)
    row = sql.execute("select account_id, token_hash from app.api_tokens").fetchone()
    assert str(row[0]) == alice[0]
    assert row[1] == hash_token(body["token"]) and body["token"] not in repr(row)
    assert r.headers["cache-control"] == "no-store"
    listed = await client.get("/api/tokens", headers=h)
    assert body["token"] not in listed.text


async def test_created_token_matches_shape(client, h):
    body = (await create(client, h)).json()
    assert re.fullmatch(r"folio_[A-Za-z0-9]{43}", body["token"])
    assert body["prefix"] == body["token"][:10]


async def test_create_with_profile_lock_and_flags(client, h):
    body = (await create(client, h, profile="work", reads_shared=False, inject_briefs=False)).json()
    assert (body["profile"], body["reads_shared"], body["inject_briefs"]) == ("work", False, False)
    assert (await create(client, h, profile="  ")).json()["profile"] is None
    assert (await create(client, h, profile="Not Valid")).status_code == 422


async def test_blank_agent_becomes_null(client, h, sql):
    assert (await create(client, h, agent="   ")).json()["agent"] is None
    assert (await create(client, h, agent=None)).json()["agent"] is None
    assert sql.execute("select count(*) from app.api_tokens where agent is not null").fetchone()[0] == 0


async def test_list_never_contains_token_or_hash(client, h):
    raws = [(await create(client, h, name=n)).json()["token"] for n in ("one", "two")]
    r = await client.get("/api/tokens", headers=h)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    rows = r.json()
    assert [x["name"] for x in rows] == ["two", "one"]
    for row in rows:
        assert set(row) == {
            "id",
            "name",
            "agent",
            "prefix",
            "created_at",
            "last_used_at",
            "scopes",
            "profile",
            "reads_shared",
            "inject_briefs",
        }
    assert "token_hash" not in r.text
    for raw in raws:
        assert raw not in r.text and hash_token(raw) not in r.text


async def test_list_only_own_tokens(client, h, make):
    await create(client, h, name="mine")
    bob = await make.login(make.account("bob", "member"))
    assert (await client.get("/api/tokens", headers=bob)).json() == []


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "   "}, {"name": "x" * 61}, {"name": "ok", "agent": "y" * 61}, {}])
async def test_create_rejects_empty_or_61_char_name_422(client, h, sql, body):
    r = await client.post("/api/tokens", json=body, headers=h)
    assert r.status_code == 422
    assert sql.execute("select count(*) from app.api_tokens").fetchone()[0] == 0


async def test_create_accepts_60_char_name(client, h):
    assert (await create(client, h, name="x" * 60)).status_code == 201


async def test_revoke_evicts_cache_and_token_then_401(client, h):
    token = (await create(client, h)).json()
    with respx.mock(assert_all_called=False) as m:
        m.get(BRIEF).respond(200, json={"USER": "", "MEMORY": ""})
        th = {"X-API-Key": token["token"]}
        assert (await client.get("/memory/api/memory/brief", headers=th)).status_code == 200
        r = await client.delete(f"/api/tokens/{token['id']}", headers=h)
        assert r.status_code == 204 and r.content == b""
        assert (await client.get("/memory/api/memory/brief", headers=th)).status_code == 401


async def test_revoke_twice_404(client, h):
    token = (await create(client, h)).json()
    assert (await client.delete(f"/api/tokens/{token['id']}", headers=h)).status_code == 204
    assert (await client.delete(f"/api/tokens/{token['id']}", headers=h)).status_code == 404


async def test_revoke_foreign_token_404(client, h, make, sql):
    token = (await create(client, h)).json()
    bob = await make.login(make.account("bob", "member"))
    assert (await client.delete(f"/api/tokens/{token['id']}", headers=bob)).status_code == 404
    assert sql.execute("select revoked_at from app.api_tokens").fetchone()[0] is None


@pytest.mark.parametrize("bad", ["nope", "123", "not-a-uuid"])
async def test_revoke_malformed_id_404_korean(client, h, bad):
    r = await client.delete(f"/api/tokens/{bad}", headers=h)
    assert r.status_code == 404
    assert re.search(r"[가-힣]", r.json()["detail"])


async def test_revoke_unknown_uuid_404(client, h):
    assert (await client.delete("/api/tokens/00000000-0000-4000-8000-0000000000ff", headers=h)).status_code == 404


async def test_tokens_endpoints_reject_api_token_401(client, h, sql):
    """A valid token is not a login proof."""
    created = (await create(client, h)).json()
    raw, token_id = created["token"], created["id"]
    for headers in ({"X-API-Key": raw}, {"Authorization": f"Bearer {raw}"}):
        for method, path in [("GET", "/api/tokens"), ("POST", "/api/tokens"), ("DELETE", f"/api/tokens/{token_id}"), ("GET", "/api/me")]:
            r = await client.request(method, path, headers=headers, json={"name": "x"} if method == "POST" else None)
            assert r.status_code == 401, (method, path, headers)
    assert sql.execute("select count(*), count(revoked_at) from app.api_tokens").fetchone() == (1, 0)


@pytest.mark.parametrize(
    "method,path",
    [("GET", "/api/tokens"), ("POST", "/api/tokens"), ("DELETE", "/api/tokens/00000000-0000-4000-8000-000000000001"), ("GET", "/api/me")],
)
async def test_endpoints_require_login_without_header(client, method, path):
    assert (await client.request(method, path)).status_code == 401


async def test_state_changes_need_folio_origin(client, h, sql):
    for origin in ("https://evil.example.com", "null", "http://folio.test"):
        r = await client.post("/api/tokens", json={"name": "x"}, headers={**h, "Origin": origin})
        assert r.status_code == 403, origin
    # No Origin: the Referer decides; neither is refused.
    no_origin = {k: v for k, v in h.items()}
    async with client.__class__(transport=client._transport, base_url=PUBLIC) as bare:
        assert (await bare.post("/api/tokens", json={"name": "x"}, headers=no_origin)).status_code == 403
        r = await bare.post("/api/tokens", json={"name": "x"}, headers={**no_origin, "Referer": PUBLIC + "/settings/tokens"})
        assert r.status_code == 201
        # Reading needs no Origin.
        assert (await bare.get("/api/tokens", headers=no_origin)).status_code == 200
    assert sql.execute("select count(*) from app.api_tokens").fetchone()[0] == 1


async def test_store_unavailable_503(client, h, monkeypatch):
    from folio_server.auth import repo
    from folio_server.shared.errors import StoreUnavailable

    async def down(*a, **k):
        raise StoreUnavailable("down")

    for name in ("list_tokens", "create_token", "revoke_token"):
        monkeypatch.setattr(repo, name, down)
    for r in [
        await client.get("/api/tokens", headers=h),
        await create(client, h),
        await client.delete("/api/tokens/00000000-0000-4000-8000-000000000001", headers=h),
    ]:
        assert r.status_code == 503
        assert r.json() == UNAVAILABLE and r.headers["retry-after"] == "30"


async def test_create_clears_negative_cache_entry(client, h, monkeypatch):
    seen = []
    auth = client.app.state.token_auth
    original = auth.forget_negative
    monkeypatch.setattr(auth, "forget_negative", lambda x: (seen.append(x), original(x))[1])
    body = (await create(client, h)).json()
    assert seen == [hash_token(body["token"])]


@pytest.mark.parametrize("scopes", [[], ["admin"], "memory", ["unknown:scope"]])
async def test_create_rejects_bad_scopes(client, h, sql, scopes):
    """A new token asks for at least one scope, and only for scopes this server knows."""
    assert (await create(client, h, scopes=scopes)).status_code == 422
    assert sql.execute("select count(*) from app.api_tokens").fetchone()[0] == 0


async def test_old_upload_only_token_cannot_reach_memories(client, make, alice):
    raw = make.token(alice[0], scopes=("sessions:write",))
    r = await client.get("/memory/api/memory/brief", headers={"X-API-Key": raw})
    assert r.status_code == 403
    assert r.json() == {"detail": "이 토큰에는 기억 권한이 없습니다"}


async def test_only_admins_may_make_a_job_report_token(client, h, make, sql):
    assert (await create(client, h, scopes=["jobs:report"])).status_code == 403
    assert sql.execute("select count(*) from app.api_tokens").fetchone()[0] == 0
    master = await make.login(make.account("owner", "master"))
    r = await create(client, master, scopes=["jobs:report"])
    assert r.status_code == 201
    assert r.json()["scopes"] == ["jobs:report"]
