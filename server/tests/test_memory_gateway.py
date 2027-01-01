"""/memory/* → memory, the same shape both ways, with the service headers (CONTRACTS 2·4장)."""

import httpx
import pytest
import respx
from tests.conftest import SERVICE_KEY, bearer

MEM = "http://memory.test"


@pytest.fixture
def owner(make):
    return make.account("owner", "master", memory_account="owner")


@pytest.fixture
def mock():
    with respx.mock(assert_all_called=False) as m:
        yield m


def seen(route) -> httpx.Request:
    return route.calls.last.request


async def test_token_call_passes_through_with_service_headers(client, make, owner, mock, sql):
    token = make.token(owner, agent="claude-code", profile="work", reads_shared=False)
    tid = str(sql.execute("select id from app.api_tokens").fetchone()[0])
    route = mock.post(f"{MEM}/api/memory/recall").mock(
        return_value=httpx.Response(200, json={"results": [], "profile": "work"}, headers={"x-memory": "1"})
    )
    r = await client.post(
        "/memory/api/memory/recall?trace=1",
        content=b'{"query":"q"}',
        headers={
            **bearer(token),
            "Content-Type": "application/json",
            "X-Folio-Account": "someone-else",
            "X-Folio-Admin": "1",
            "X-Folio-Service-Key": "forged",
            "Cookie": "folio_session=abc",
        },
    )
    assert r.status_code == 200
    assert r.json() == {"results": [], "profile": "work"}
    assert r.headers["x-memory"] == "1"
    req = seen(route)
    assert req.url.path == "/api/memory/recall" and req.url.query == b"trace=1"
    assert req.content == b'{"query":"q"}'
    h = req.headers
    assert h["x-folio-service-key"] == SERVICE_KEY
    assert h["x-folio-account"] == "owner"
    assert h["x-folio-key-id"] == tid
    assert h["x-folio-profile-lock"] == "work"
    assert h["x-folio-agent"] == "claude-code"
    assert h["x-folio-reads-shared"] == "0" and h["x-folio-inject-briefs"] == "1"
    assert h["x-folio-admin"] == "1"  # the account is the master
    assert h["content-type"] == "application/json"
    # The caller's credentials never reach memory.
    assert "authorization" not in h and "x-api-key" not in h and "cookie" not in h


async def test_x_api_key_works_like_the_sdk_sends_it(client, make, owner, mock):
    token = make.token(owner)
    route = mock.get(f"{MEM}/api/memory/brief").mock(return_value=httpx.Response(200, json={"USER": "u", "MEMORY": "m"}))
    r = await client.get("/memory/api/memory/brief", headers={"X-API-Key": token})
    assert r.status_code == 200 and r.json() == {"USER": "u", "MEMORY": "m"}
    assert "x-folio-profile-lock" not in seen(route).headers


async def test_member_token_is_not_admin_and_memory_account_is_used(client, make, mock):
    member = make.account("friend", "member", memory_account="friend-mem")
    token = make.token(member)
    route = mock.get(f"{MEM}/api/memory/pages").mock(return_value=httpx.Response(200, json={"pages": []}))
    await client.get("/memory/api/memory/pages", headers=bearer(token))
    h = seen(route).headers
    assert h["x-folio-account"] == "friend-mem"
    assert "x-folio-admin" not in h


async def test_browser_session_reaches_memory_too(client, make, owner, mock):
    h = await make.login(owner)
    route = mock.get(f"{MEM}/api/memory/episodes").mock(return_value=httpx.Response(200, json={"episodes": [], "next_before_id": None}))
    r = await client.get("/memory/api/memory/episodes?limit=5", headers=h)
    assert r.status_code == 200
    sent = seen(route).headers
    assert sent["x-folio-account"] == "owner" and sent["x-folio-admin"] == "1"
    assert "x-folio-key-id" not in sent and "x-folio-agent" not in sent


async def test_session_state_change_needs_folio_origin(client, make, owner, mock):
    h = await make.login(owner)
    route = mock.post(f"{MEM}/api/memory/cards/1/approve").mock(return_value=httpx.Response(200, json={}))
    r = await client.post("/memory/api/memory/cards/1/approve", headers={**h, "Origin": "https://evil.example.com"})
    assert r.status_code == 403 and not route.called
    assert (await client.post("/memory/api/memory/cards/1/approve", headers=h)).status_code == 200


async def test_no_credentials_401_and_jobs_only_token_403(client, make, owner, mock):
    route = mock.get(f"{MEM}/api/memory/brief")
    assert (await client.get("/memory/api/memory/brief")).status_code == 401
    jobs = make.token(owner, scopes=("jobs:report",))
    assert (await client.get("/memory/api/memory/brief", headers=bearer(jobs))).status_code == 403
    assert not route.called


async def test_answers_and_errors_pass_through_unchanged(client, make, owner, mock):
    token = make.token(owner)
    mock.post(f"{MEM}/api/memory/episodes").mock(return_value=httpx.Response(422, json={"detail": "kind must be event|note|legacy"}))
    r = await client.post("/memory/api/memory/episodes", json={"kind": "x"}, headers=bearer(token))
    assert r.status_code == 422 and r.json() == {"detail": "kind must be event|note|legacy"}
    mock.delete(f"{MEM}/api/memory/thing").mock(return_value=httpx.Response(204))
    assert (await client.delete("/memory/api/memory/thing", headers=bearer(token))).status_code == 204


async def test_set_cookie_from_memory_is_dropped(client, make, owner, mock):
    token = make.token(owner)
    mock.get(f"{MEM}/health").mock(return_value=httpx.Response(200, json={"ok": True}, headers={"set-cookie": "x=1"}))
    r = await client.get("/memory/health", headers=bearer(token))
    assert r.status_code == 200 and "set-cookie" not in r.headers


async def test_streaming_answer_arrives_whole(client, make, owner, mock):
    token = make.token(owner)
    chunks = [b"data: one\n\n", b"data: two\n\n"]
    mock.post(f"{MEM}/mcp").mock(
        return_value=httpx.Response(200, stream=httpx.ByteStream(b"".join(chunks)), headers={"content-type": "text/event-stream"})
    )
    r = await client.post("/memory/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers=bearer(token))
    assert r.status_code == 200 and r.content == b"".join(chunks)
    assert r.headers["content-type"].startswith("text/event-stream")


async def test_body_too_large_is_refused_before_memory(client, app, make, owner, mock):
    app.state.settings.memory_max_body = 100
    token = make.token(owner)
    route = mock.post(f"{MEM}/api/memory/episodes")
    r = await client.post("/memory/api/memory/episodes", content=b"x" * 101, headers=bearer(token))
    assert r.status_code == 413 and not route.called


@pytest.mark.parametrize(
    "path", ["/memory/api/%2e%2e/admin", "/memory/api/memory%2fbrief", "/memory/a/%2e/b", "/memory/a%5cb", "/memory/api/memory/ai%0A"]
)
async def test_odd_paths_are_refused(client, make, owner, mock, path):
    token = make.token(owner)
    r = await client.get(path, headers=bearer(token))
    assert r.status_code == 404


async def test_memory_down_or_slow(client, make, owner, mock):
    token = make.token(owner)
    mock.get(f"{MEM}/api/memory/brief").mock(side_effect=httpx.ConnectError("down"))
    r = await client.get("/memory/api/memory/brief", headers=bearer(token))
    assert r.status_code == 502
    mock.get(f"{MEM}/api/memory/brief").mock(side_effect=httpx.ReadTimeout("slow"))
    r = await client.get("/memory/api/memory/brief", headers=bearer(token))
    assert r.status_code == 504


async def test_usage_reads_memory_usage_for_admins(client, make, owner, mock):
    # memory GET /api/memory/usage, as it answers.
    data = {
        "usage": [
            {
                "day": "2026-12-20",
                "provider": "voyage",
                "model": "voyage-3",
                "purpose": "embed",
                "calls": 3,
                "input_tokens": 120,
                "output_tokens": None,
                "cache_read_tokens": 80,
                "cache_write_tokens": 0,
                "rate_limited": 0,
                "avg_latency_ms": 81.0,
                "input_usd": 0.0000024,
                "output_usd": None,
            }
        ],
        "jobs": [{"kind": "dream", "status": "done", "n": 2}],
        "first_day": "2026-12-01",
        "dream_by_profile": [{"profile": "personal", "calls": 4, "usd": 1.5}],
    }
    route = mock.get(f"{MEM}/api/memory/usage").mock(return_value=httpx.Response(200, json=data))
    h = await make.login(owner)
    r = await client.get("/api/usage?days=7", headers=h)
    assert r.status_code == 200 and r.json() == data
    req = seen(route)
    assert req.url.params["days"] == "7" and req.headers["x-folio-admin"] == "1"
    member = await make.login(make.account("friend", "member"))
    assert (await client.get("/api/usage", headers=member)).status_code == 403
    mock.get(f"{MEM}/api/memory/usage").mock(return_value=httpx.Response(500, text="boom"))
    assert (await client.get("/api/usage", headers=h)).status_code == 502
    # A shape other than the promised one is memory's fault, said as such, not passed on.
    mock.get(f"{MEM}/api/memory/usage").mock(return_value=httpx.Response(200, json={"days": 30, "rows": []}))
    r = await client.get("/api/usage", headers=h)
    assert r.status_code == 502 and r.json()["detail"] == "기억 서버의 사용량 모양이 약속과 다릅니다"


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/mcp/search"),
        ("GET", "/mcp/memories"),
        ("GET", "/api/v1/memories/"),
        ("GET", "/api/summary"),
        ("GET", "/api/dream/runs"),
        ("GET", "/api/sessions/x"),
        ("POST", "/mcp/v1/memories/"),
        ("POST", "/mcp/v2/memories/search/"),
        ("GET", "/mcp/v1/ping/"),
        ("POST", "/mcp/v3/memories/add/"),
        ("GET", "/mcp/v1/event/00000000-0000-4000-8000-000000000001/"),
        ("POST", "/mcp/v3/memories/search/"),
    ],
)
async def test_old_mem0_routes_are_gone(client, make, owner, mock, method, path):
    route = mock.route(host="memory.test").mock(return_value=httpx.Response(200, json={}))
    token = make.token(owner)
    body = {"query": "q", "messages": [{"role": "user", "content": "hi"}]} if method == "POST" else None
    for auth in (bearer(token), {"Authorization": f"Token {token}"}, await make.login(owner)):
        r = await client.request(method, path, json=body, headers=auth)
        assert r.status_code == 404
        assert not [name for name in r.headers if name.startswith("x-folio")]
    assert not route.called


async def _chunks(*parts: bytes):
    for part in parts:
        yield part


async def test_session_lines_upload_streams_through_unchanged(client, make, owner, mock):
    token = make.token(owner, agent="claude-code")
    route = mock.post(f"{MEM}/api/sessions/sess-1/lines").mock(return_value=httpx.Response(200, json={"stored": 2}))
    lines = [b'{"lines":[{"uuid":"a","role":"user","text":"hi"},', b'{"uuid":"b","role":"assistant","text":"yo"}]}']
    # No Content-Length: the body arrives in chunks, as a large upload would.
    r = await client.post(
        "/memory/api/sessions/sess-1/lines?profile=work",
        content=_chunks(*lines),
        headers={**bearer(token), "Content-Type": "application/json"},
    )
    assert r.status_code == 200 and r.json() == {"stored": 2}
    req = seen(route)
    assert req.url.path == "/api/sessions/sess-1/lines" and req.url.params["profile"] == "work"
    assert req.content == b"".join(lines)
    assert req.headers["x-folio-agent"] == "claude-code"


async def test_a_chunked_body_past_the_limit_is_cut_off(client, app, make, owner, mock):
    app.state.settings = app.state.settings.model_copy(update={"memory_max_body": 10})
    token = make.token(owner)
    mock.post(f"{MEM}/api/sessions/s/lines").mock(return_value=httpx.Response(200, json={}))
    r = await client.post("/memory/api/sessions/s/lines", content=_chunks(b"x" * 6, b"y" * 6), headers=bearer(token))
    assert r.status_code == 413
    # Up to the limit is fine.
    r = await client.post("/memory/api/sessions/s/lines", content=_chunks(b"x" * 5, b"y" * 5), headers=bearer(token))
    assert r.status_code == 200


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/memory/stats"),
        ("GET", "/api/memory/profiles"),
        ("GET", "/api/memory/pages/fact/home"),
        ("POST", "/api/memory/cards/3/approve"),
        ("PUT", "/api/memory/brief"),
        ("GET", "/health"),
    ],
)
async def test_every_memory_path_is_forwarded_one_to_one(client, make, owner, mock, method, path):
    token = make.token(owner)
    route = mock.route(method=method, url=f"{MEM}{path}").mock(return_value=httpx.Response(200, json={"ok": True}))
    r = await client.request(method, f"/memory{path}", headers=bearer(token), json={} if method in ("POST", "PUT") else None)
    assert r.status_code == 200 and route.called


@pytest.mark.parametrize(
    "path", ["/api/memory/ai", "/api/memory/ai/keys/openai", "/api/memory/a%69/llm", "/api//memory/ai", "/api/memory/AI/llm"]
)
async def test_tokens_never_reach_the_ai_settings(client, make, owner, mock, path):
    """A master's token is an admin in memory. The keys and models are still only for a signed-in person."""
    route = mock.route(host="memory.test").mock(return_value=httpx.Response(200, json={}))
    r = await client.put(f"/memory{path}", json={}, headers=bearer(make.token(owner, agent="claude-code")))
    assert r.status_code == 403 and not route.called


async def test_ai_settings_are_for_signed_in_admins(client, make, owner, mock):
    route = mock.put(f"{MEM}/api/memory/ai/llm").mock(return_value=httpx.Response(200, json={}))
    member = await make.login(make.account("friend", "member"))
    assert (await client.put("/memory/api/memory/ai/llm", json={}, headers=member)).status_code == 403
    assert not route.called
    assert (await client.put("/memory/api/memory/ai/llm", json={}, headers=await make.login(owner))).status_code == 200
    assert seen(route).headers["x-folio-admin"] == "1"
