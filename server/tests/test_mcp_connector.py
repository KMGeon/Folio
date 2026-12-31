"""Remote MCP endpoint for cloud connectors (mcp/router.py): its tools call the memory service."""

import json

import httpx
import pytest
import respx

from folio_memory.brief_file import NOTICE

URL = "/mcp/connector"
MEM = "http://memory.test/api/memory"


@pytest.fixture
def memory():
    with respx.mock(assert_all_called=False) as m:
        yield m


@pytest.fixture
def token(make):
    return make.token(make.account("owner", "admin"), agent="laptop", profile="personal")


def _bearer(token):
    return {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}


async def _rpc(client, token, method, params=None, mid=1):
    msg = {"jsonrpc": "2.0", "id": mid, "method": method}
    if params is not None:
        msg["params"] = params
    return await client.post(URL, json=msg, headers=_bearer(token))


async def _call(client, token, name, args):
    r = await _rpc(client, token, "tools/call", {"name": name, "arguments": args})
    assert r.status_code == 200
    return r.json()["result"]


async def test_requires_token(client):
    r = await client.post(URL, json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert r.status_code == 401
    assert (await client.get(URL)).status_code == 401


async def test_initialize_and_tools_list(client, token):
    r = await _rpc(client, token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
    assert r.status_code == 200
    res = r.json()["result"]
    assert res["protocolVersion"] == "2025-06-18"
    assert res["serverInfo"]["name"] == "folio-memory"
    assert "tools" in res["capabilities"]
    unknown = await _rpc(client, token, "initialize", {"protocolVersion": "1999-01-01"})
    assert unknown.json()["result"]["protocolVersion"] == "2025-06-18"
    tools = (await _rpc(client, token, "tools/list")).json()["result"]["tools"]
    assert [t["name"] for t in tools] == ["search_memories", "add_memory", "get_brief", "update_brief"]


async def test_search_calls_recall_as_the_token(client, token, memory):
    route = memory.post(f"{MEM}/recall").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {"text": "Uses uv for Python", "title": "Tooling", "repo": "folio", "date": "2026-12-01T00:00:00+00:00", "score": 0.9},
                    {"text": "Prefers Korean answers", "title": None, "repo": None, "page": None, "date": None},
                ],
                "profile": "personal",
            },
        )
    )
    res = await _call(client, token, "search_memories", {"query": " python tooling ", "limit": 99, "repo": "folio"})
    assert res["isError"] is False
    text = res["content"][0]["text"]
    assert "1. [Tooling] Uses uv for Python (folio, 2026-12-01)" in text
    assert "2. Prefers Korean answers" in text
    req = route.calls.last.request
    assert json.loads(req.content) == {"query": "python tooling", "top_k": 20, "repo": "folio", "agent": "claude-connector"}
    assert req.headers["x-folio-profile-lock"] == "personal"
    assert req.headers["x-folio-agent"] == "laptop"
    assert req.headers["x-folio-account"] == "owner"


async def test_search_shows_the_evidence_notes_of_a_page(client, token, memory):
    """A page is a summary: the notes behind it keep the exact detail (47s). They follow the page text, not indented."""
    page = {
        "text": "[work/pay] Payments\nPayment settings\n\n- The timeout was adjusted",
        "title": "Payments",
        "page": "work/pay",
        "date": "2026-12-20T05:10:00+00:00",
        "evidence": [
            {
                "id": "episode:341",
                "text": "The timeout went from 30s to 47s\nafter the March 7 outage",
                "date": "2026-03-08T09:00:00+00:00",
            },
            {"id": "episode:355", "text": "Retries stop after 3 tries", "date": None},
        ],
    }
    note = {"text": "The timeout review is on Friday", "title": None, "page": None, "date": None, "evidence": []}
    memory.post(f"{MEM}/recall").mock(return_value=httpx.Response(200, json={"results": [page, note]}))
    text = (await _call(client, token, "search_memories", {"query": "payment timeout"}))["content"][0]["text"]
    assert text.splitlines()[3:] == [
        "- The timeout was adjusted (work/pay, 2026-12-20)",
        "evidence note (2026-03-08): The timeout went from 30s to 47s after the March 7 outage",
        "evidence note: Retries stop after 3 tries",
        "2. The timeout review is on Friday",
    ]
    # An older memory sends no `evidence`: its answer reads as it did.
    old = [
        {"text": "Uses uv for Python", "title": "Tooling", "repo": "folio", "date": "2026-12-01T00:00:00+00:00"},
        {"text": "Prefers Korean answers"},
    ]
    memory.post(f"{MEM}/recall").mock(return_value=httpx.Response(200, json={"results": old}))
    text = (await _call(client, token, "search_memories", {"query": "tooling"}))["content"][0]["text"]
    assert text == "1. [Tooling] Uses uv for Python (folio, 2026-12-01)\n2. Prefers Korean answers"


async def test_search_empty_and_failure(client, token, memory):
    memory.post(f"{MEM}/recall").mock(return_value=httpx.Response(200, json={"results": []}))
    assert (await _call(client, token, "search_memories", {"query": "x"}))["content"][0]["text"] == "No matching memories."
    memory.post(f"{MEM}/recall").mock(return_value=httpx.Response(500, json={}))
    res = await _call(client, token, "search_memories", {"query": "x"})
    assert res["isError"] is True and "HTTP 500" in res["content"][0]["text"]
    assert (await _call(client, token, "search_memories", {}))["isError"] is True


async def test_add_writes_an_episode(client, token, memory):
    route = memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(200, json={"id": 1, "created": True, "profile": "personal"}))
    res = await _call(client, token, "add_memory", {"text": "We deploy with blue-green.", "repo": "folio"})
    assert res == {"content": [{"type": "text", "text": "Saved."}], "isError": False}
    body = json.loads(route.calls.last.request.content)
    assert body["body"] == "We deploy with blue-green." and body["repo"] == "folio"
    assert body["kind"] == "event" and body["agent"] == "claude-connector"
    assert body["idempotency_key"].startswith("mcp:")
    # The same fact twice is the same episode.
    await _call(client, token, "add_memory", {"text": "We deploy with blue-green.", "repo": "folio"})
    assert json.loads(route.calls.last.request.content)["idempotency_key"] == body["idempotency_key"]
    assert (await _call(client, token, "add_memory", {"text": "  "}))["isError"] is True


async def test_the_repository_is_repo_and_the_older_name_still_works(client, token, memory):
    recall = memory.post(f"{MEM}/recall").mock(return_value=httpx.Response(200, json={"results": []}))
    episodes = memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(200, json={"id": 1}))
    for args, want in (
        ({"repo": "folio"}, "folio"),
        ({"agent_id": "folio"}, "folio"),
        ({"repo": "folio", "agent_id": "other"}, "folio"),
        ({"repo": " ", "agent_id": "folio"}, "folio"),
        ({}, None),
    ):
        await _call(client, token, "search_memories", {"query": "x", **args})
        await _call(client, token, "add_memory", {"text": "x", **args})
        for route in (recall, episodes):
            request = route.calls.last.request
            assert json.loads(request.content).get("repo") == want, args
            assert request.headers["x-folio-agent"] == "laptop"  # neither says which agent this is
    tools = {t["name"]: t["inputSchema"]["properties"] for t in (await _rpc(client, token, "tools/list")).json()["result"]["tools"]}
    for name in ("search_memories", "add_memory"):
        assert "repo" in tools[name] and "agent_id" not in tools[name]


async def test_add_says_who_said_it(client, token, memory):
    route = memory.post(f"{MEM}/episodes").mock(return_value=httpx.Response(200, json={"id": 1, "created": True, "profile": "personal"}))
    sent = []
    for extra in ({"said_by_user": True}, {"said_by_user": False}, {}, {"said_by_user": "yes"}):
        await _call(client, token, "add_memory", {"text": "Likes tables.", **extra})
        sent.append(json.loads(route.calls.last.request.content))
    assert [b.get("origin", "absent") for b in sent] == ["user", "inferred", "absent", "absent"]
    # A guess saved earlier must not make the user's own words a duplicate.
    assert len({b["idempotency_key"] for b in sent}) == 3


async def test_get_brief(client, token, memory):
    body = {"shared": "## Me\nKorean.", "agent": "claude-code", "agent_body": "Use context7.", "agent_version": 2}
    memory.get(f"{MEM}/brief").mock(return_value=httpx.Response(200, json=body))
    res = await _call(client, token, "get_brief", {})
    # The notice is on the shared part only: the agent's own part is its instructions.
    want = f"# Shared\n{NOTICE}\n\n## Me\nKorean.\n\n# For claude-code (version 2)\nUse context7."
    assert res["content"][0]["text"] == want
    memory.get(f"{MEM}/brief").mock(return_value=httpx.Response(200, json={**body, "shared": "", "agent_body": ""}))
    empty = await _call(client, token, "get_brief", {})
    assert empty["content"][0]["text"] == "# For claude-code (version 2)\n(empty: update_brief can fill it)"


async def test_brief_tools_say_what_each_part_is(client, token):
    tools = {t["name"]: t["description"] for t in (await _rpc(client, token, "tools/list")).json()["result"]["tools"]}
    assert "reference" in tools["get_brief"] and "instructions for every agent" not in tools["get_brief"]
    assert "automatically" in tools["update_brief"] and "only they edit it" not in tools["update_brief"]


async def test_update_brief_writes_only_this_agents_scope(client, token, memory):
    route = memory.put(f"{MEM}/brief").mock(return_value=httpx.Response(200, json={"status": "applied", "brief_version": 3}))
    res = await _call(client, token, "update_brief", {"body": "- Use Firefox.", "base_version": 2})
    assert res == {"content": [{"type": "text", "text": "Updated laptop's part (version 3)."}], "isError": False}
    assert json.loads(route.calls[0].request.content) == {"scope": "laptop", "body": "- Use Firefox.", "base_version": 2}
    route.mock(return_value=httpx.Response(200, json={"status": "stale"}))
    stale = await _call(client, token, "update_brief", {"body": "x", "base_version": 2})
    assert stale["isError"] and "get_brief again" in stale["content"][0]["text"]
    bad = await _call(client, token, "update_brief", {"body": "x"})
    assert bad["isError"]


async def test_memory_unreachable_is_a_tool_error(client, token, memory):
    memory.post(f"{MEM}/recall").mock(side_effect=httpx.ConnectError("down"))
    res = await _call(client, token, "search_memories", {"query": "x"})
    assert res == {"content": [{"type": "text", "text": "The memory server is unreachable."}], "isError": True}
    memory.post(f"{MEM}/recall").mock(side_effect=httpx.ReadTimeout("slow"))
    assert (await _call(client, token, "search_memories", {"query": "x"}))["content"][0]["text"] == "The memory server timed out."


async def test_protocol_errors(client, token):
    assert (await _rpc(client, token, "nope")).json()["error"]["code"] == -32601
    bad = await _rpc(client, token, "tools/call", {"name": "rm", "arguments": {}})
    assert bad.json()["error"]["code"] == -32602
    r = await client.post(URL, content=b"{not json", headers=_bearer(token))
    assert r.status_code == 400 and r.json()["error"]["code"] == -32700
    note = await client.post(URL, json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=_bearer(token))
    assert note.status_code == 202
    batch = await client.post(
        URL, json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "id": 2, "method": "ping"}], headers=_bearer(token)
    )
    assert [m["id"] for m in batch.json()] == [1, 2]
    assert (await client.post(URL, json=[], headers=_bearer(token))).status_code == 400


async def test_no_stream_and_no_sessions(client, token):
    r = await client.get(URL, headers=_bearer(token))
    assert r.status_code == 405 and r.headers["allow"] == "POST"


async def test_jobs_only_token_cannot_use_it(client, make):
    jobs = make.token(make.account("ops", "admin"), scopes=("jobs:report",))
    assert (await _rpc(client, jobs, "ping")).status_code == 403
