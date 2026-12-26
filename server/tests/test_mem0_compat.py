"""mem0 Platform compatibility (mem0_compat): the requests mem0ai 2.x MemoryClient really sends.

The shapes come from mem0ai 2.2.1 `mem0/client/main.py`: `Authorization: Token <key>`,
GET /v1/ping/ (reads user_email, org_id, project_id), POST /v3/memories/add/ with
{"messages": [...], **kwargs}, POST /v3/memories/search/ with {"query", **kwargs}
(filters, top_k, threshold, rerank), and GET /v1/event/{id}/ polled by the caller.
"""

import json
from datetime import UTC, datetime

import httpx
import pytest
import respx

from folio_server.mem0_compat import service

MEM = "http://memory.test/api/memory"
HEADERS = {"X-Mem0-Client": "mem0-python/2.2.1", "Mem0-User-ID": "anon-1", "Content-Type": "application/json", "Accept": "*/*"}


@pytest.fixture
def owner(make):
    return make.account("owner", "admin", email="owner@example.com")


@pytest.fixture
def token(make, owner):
    return make.token(owner, agent="hermes")


def mem0(token):
    return {**HEADERS, "Authorization": f"Token {token}"}


@pytest.fixture
def memory():
    with respx.mock(assert_all_called=False) as m:
        yield m


def calls(sql):
    return {(r[0], r[1]): r[2] for r in sql.execute("select route, agent, calls from app.mem0_compat_calls").fetchall()}


# ---------- ping ----------


async def test_ping_answers_what_the_client_reads(client, token, sql):
    r = await client.get("/mcp/v1/ping/", headers=mem0(token))
    assert r.status_code == 200
    assert r.json() == {
        "status": "ok",
        "message": "API key is valid",
        "user_email": "owner@example.com",
        "org_id": None,
        "project_id": None,
    }
    assert r.headers["deprecation"] == "true"
    assert calls(sql) == {("ping", "hermes"): 1}


@pytest.mark.parametrize("auth", [None, "Token ", "Token folio_" + "n" * 43, "Basic abc"])
async def test_a_bad_or_missing_key_is_refused_with_a_detail(client, auth):
    headers = {**HEADERS, **({"Authorization": auth} if auth else {})}
    r = await client.get("/mcp/v1/ping/", headers=headers)
    assert r.status_code == 401 and isinstance(r.json()["detail"], str)


async def test_folio_schemes_and_scope_rules_hold_here_too(client, make, owner, token):
    assert (await client.get("/mcp/v1/ping/", headers={"Authorization": f"Bearer {token}"})).status_code == 200
    jobs = make.token(owner, scopes=("jobs:report",))
    assert (await client.get("/mcp/v1/ping/", headers=mem0(jobs))).status_code == 403


async def test_a_browser_session_is_not_a_mem0_key(client, make, owner):
    h = await make.login(owner)
    assert (await client.get("/mcp/v1/ping/", headers=h)).status_code == 401


# ---------- add and its event ----------

ADD = {
    "messages": [
        {"role": "user", "content": "I moved to Busan last month."},
        {"role": "assistant", "content": [{"type": "text", "text": "Noted: you live in Busan."}]},
    ],
    "user_id": "owner",
    "agent_id": "hermes",
    "metadata": {"source": "hermes"},
}


async def test_add_writes_an_episode_and_returns_a_pollable_event(client, token, memory, sql):
    route = memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(200, json={"id": 7, "created": True, "profile": "personal"}))
    r = await client.post("/mcp/v3/memories/add/", content=json.dumps(ADD), headers=mem0(token))
    assert r.status_code == 200 and r.headers["deprecation"] == "true"
    out = r.json()
    assert out["status"] == "SUCCEEDED" and set(out) == {"event_id", "status"}

    sent = route.calls.last.request
    body = json.loads(sent.content)
    assert body["body"] == "user: I moved to Busan last month.\nassistant: Noted: you live in Busan."
    assert body["kind"] == "event" and body["agent"] == "hermes" and "profile" not in body
    assert body["idempotency_key"].startswith("mem0:")
    assert sent.headers["x-folio-account"] == "owner" and sent.headers["x-folio-agent"] == "hermes"

    ev = await client.get(f"/mcp/v1/event/{out['event_id']}/", headers=mem0(token))
    assert ev.status_code == 200
    data = ev.json()
    assert (data["event_id"], data["status"], data["event_type"]) == (out["event_id"], "SUCCEEDED", "ADD")
    assert data["payload"] == {"episode_id": 7, "created": True, "profile": "personal"}
    assert data["results"] == [{"id": "episode:7", "event": "ADD"}]
    assert calls(sql) == {("add", "hermes"): 1, ("event", "hermes"): 1}


async def test_the_same_add_twice_is_the_same_episode(client, token, memory):
    route = memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(200, json={"id": 7, "created": False, "profile": "personal"}))
    for _ in range(2):
        await client.post("/mcp/v3/memories/add/", json=ADD, headers=mem0(token))
    first, second = (json.loads(c.request.content)["idempotency_key"] for c in route.calls)
    assert first == second
    other = {**ADD, "messages": [{"role": "user", "content": "Something else."}]}
    await client.post("/mcp/v3/memories/add/", json=other, headers=mem0(token))
    assert json.loads(route.calls.last.request.content)["idempotency_key"] != first


async def test_run_id_is_the_session_and_the_configured_profile_is_used(client, app, token, memory):
    app.state.settings = app.state.settings.model_copy(update={"mem0_compat_profiles": {"hermes": "personal"}})
    route = memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(200, json={"id": 8, "created": True, "profile": "personal"}))
    await client.post("/mcp/v3/memories/add/", json={**ADD, "run_id": "run-42"}, headers=mem0(token))
    body = json.loads(route.calls.last.request.content)
    assert body["session_id"] == "run-42" and body["profile"] == "personal"


async def test_a_locked_token_leaves_the_profile_to_memory(client, app, make, owner, memory):
    app.state.settings = app.state.settings.model_copy(update={"mem0_compat_profiles": {"hermes": "personal"}})
    locked = make.token(owner, agent="hermes", profile="work")
    route = memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(200, json={"id": 9, "created": True, "profile": "work"}))
    await client.post("/mcp/v3/memories/add/", json=ADD, headers=mem0(locked))
    req = route.calls.last.request
    assert "profile" not in json.loads(req.content) and req.headers["x-folio-profile-lock"] == "work"


async def test_add_refusals_come_back_in_mem0_shape(client, token, memory, sql):
    long = {"messages": [{"role": "user", "content": "x" * 20_001}], "user_id": "owner"}
    r = await client.post("/mcp/v3/memories/add/", json=long, headers=mem0(token))
    assert r.status_code == 400 and r.json()["error"] == "400 Bad Request" and "20000" in r.json()["details"]["message"]
    empty = {"messages": [{"role": "user", "content": "   "}], "user_id": "owner"}
    assert (await client.post("/mcp/v3/memories/add/", json=empty, headers=mem0(token))).status_code == 400
    assert (await client.post("/mcp/v3/memories/add/", json={"user_id": "x"}, headers=mem0(token))).status_code == 422

    memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(422, json={"detail": "bad profile"}))
    r = await client.post("/mcp/v3/memories/add/", json=ADD, headers=mem0(token))
    assert r.status_code == 400 and r.json()["details"]["message"] == "bad profile"
    memory.post(f"{MEM}/episodes").mock(side_effect=httpx.ConnectError("down"))
    r = await client.post("/mcp/v3/memories/add/", json=ADD, headers=mem0(token))
    assert r.status_code == 502 and r.json()["error"] == "502 Bad Gateway"
    # No event is made for an add that did not land.
    assert sql.execute("select count(*) from app.mem0_events").fetchone()[0] == 0


async def test_events_are_per_account_and_unknown_ones_are_404(client, make, token, memory):
    memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(200, json={"id": 1, "created": True, "profile": "personal"}))
    event_id = (await client.post("/mcp/v3/memories/add/", json=ADD, headers=mem0(token))).json()["event_id"]
    stranger = make.token(make.account("other", "member"), agent="hermes")
    for headers, path in [(mem0(stranger), event_id), (mem0(token), "00000000-0000-4000-8000-000000000000"), (mem0(token), "nope")]:
        r = await client.get(f"/mcp/v1/event/{path}/", headers=headers)
        assert r.status_code == 404 and r.json()["details"]["message"] == "event not found"


# ---------- search ----------

RECALL = {
    "results": [
        {
            "id": "page:12",
            "source_type": "page",
            "text": "Lives in Busan since 2026-11.",
            "page": "fact/home",
            "title": "Home",
            "profile": "personal",
            "repo": None,
            "agent": "hermes",
            "date": "2026-12-01T00:00:00+00:00",
            "score": 0.91,
            "episode_kind": None,
            "kept": True,
        }
    ],
    "profile": "personal",
}


async def test_search_calls_recall_and_answers_in_mem0_shape(client, app, token, memory, sql):
    app.state.settings = app.state.settings.model_copy(update={"mem0_compat_profiles": {"hermes": "personal"}})
    route = memory.post(f"{MEM}/recall").mock(return_value=httpx.Response(200, json=RECALL))
    payload = {
        "query": "where does the user live?",
        "filters": {"AND": [{"user_id": "owner"}, {"agent_id": "hermes"}]},
        "top_k": 50,
        "threshold": 0.3,
    }
    r = await client.post("/mcp/v3/memories/search/", json=payload, headers=mem0(token))
    assert r.status_code == 200 and r.headers["deprecation"] == "true"
    assert r.json() == {
        "results": [
            {
                "id": "page:12",
                "memory": "Lives in Busan since 2026-11.",
                "score": 0.91,
                "user_id": "owner",
                "agent_id": "hermes",
                "metadata": {"source_type": "page", "title": "Home", "page": "fact/home", "profile": "personal"},
                "categories": [],
                "expiration_date": None,
                "created_at": "2026-12-01T00:00:00+00:00",
                "updated_at": "2026-12-01T00:00:00+00:00",
            }
        ]
    }
    assert json.loads(route.calls.last.request.content) == {
        "query": "where does the user live?",
        "top_k": 20,
        "min_score": 0.3,
        "profile": "personal",
    }
    assert calls(sql) == {("search", "hermes"): 1}


async def test_search_carries_the_evidence_notes_of_a_page_in_metadata(client, token, memory):
    """A page is a summary: the notes behind it keep the exact detail. `memory` stays the page text."""
    notes = [{"id": "episode:7", "text": "Moved to Busan on 2026-11-03.", "date": "2026-11-03T09:00:00+00:00"}]
    page = RECALL["results"][0]
    answer = {"results": [{**page, "evidence": notes}, {**page, "id": "page:13", "evidence": []}]}
    memory.post(f"{MEM}/recall").mock(return_value=httpx.Response(200, json=answer))
    r = await client.post("/mcp/v3/memories/search/", json={"query": "when did the user move?"}, headers=mem0(token))
    first, second = r.json()["results"]
    assert first["memory"] == "Lives in Busan since 2026-11." and first["metadata"]["evidence"] == notes
    assert "evidence" not in second["metadata"]  # nothing to carry: the same as an older memory, which sends no such field


async def test_search_defaults_and_failures(client, token, memory):
    route = memory.post(f"{MEM}/recall").mock(return_value=httpx.Response(200, json={"results": []}))
    r = await client.post(
        "/mcp/v3/memories/search/", json={"query": "q", "filters": {"user_id": "owner"}, "rerank": False}, headers=mem0(token)
    )
    assert r.json() == {"results": []}
    assert json.loads(route.calls.last.request.content) == {"query": "q", "top_k": 10, "rerank": False}
    memory.post(f"{MEM}/recall").mock(side_effect=httpx.ReadTimeout("slow"))
    r = await client.post("/mcp/v3/memories/search/", json={"query": "q"}, headers=mem0(token))
    assert r.status_code == 504 and r.json()["error"] == "504 Gateway Timeout"


def test_filter_agent_reads_only_plain_names():
    assert service.filter_agent({"agent_id": "a"}) == "a"
    assert service.filter_agent({"AND": [{"user_id": "u"}, {"agent_id": "b"}]}) == "b"
    assert service.filter_agent({"agent_id": {"in": ["a", "b"]}}) is None
    assert service.filter_agent({"OR": [{"agent_id": "a"}]}) is None


# ---------- what it does not do ----------


async def test_the_old_mem0_routes_stay_gone(client, token):
    for method, path in [
        ("POST", "/mcp/search"),
        ("GET", "/mcp/memories"),
        ("POST", "/mcp/v1/memories/"),
        ("POST", "/mcp/v2/memories/search/"),
    ]:
        assert (await client.request(method, path, headers=mem0(token))).status_code in (404, 405), path


async def test_the_counter_adds_up_per_day(client, token, sql):
    for _ in range(3):
        await client.get("/mcp/v1/ping/", headers=mem0(token))
    (day, n, last) = sql.execute("select day, calls, last_at from app.mem0_compat_calls").fetchone()
    assert n == 3 and day == datetime.now(UTC).date() and last is not None


def test_profiles_setting_takes_only_profile_names():
    from pydantic import SecretStr, ValidationError

    from folio_server.config import Settings

    with pytest.raises(ValidationError):
        Settings(server_database_url=SecretStr("postgresql://x"), mem0_compat_profiles={"hermes": "Not A Profile"})
