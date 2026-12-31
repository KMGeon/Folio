"""`GET /api/usage/agents`: memory's traces of each agent, with the agent table and the inbox added."""

import httpx
import pytest
import respx

from folio_server.agents import service as agents
from folio_server.shared.errors import StoreUnavailable

MEM = "http://memory.test/api/memory/usage/agents"
DAYS = ["2026-12-30", "2026-12-31"]


@pytest.fixture
def mock():
    with respx.mock(assert_all_called=False) as m:
        yield m


def trace(agent, **kw):
    """One agent as memory answers it."""
    blank = {
        "agent": agent,
        "tools": [],
        "recalls": [0, 0],
        "recalls_auto": 0,
        "recalls_found": 0,
        "saved": [0, 0],
        "sessions": [0, 0],
        "sessions_total": 0,
        "hours": [0] * 24,
        "notes": {"used": 0, "kept": 0, "held": 0, "unread": 0},
        "repos": [],
    }
    return {**blank, **kw}


def answer(*agents, zone="Asia/Seoul"):
    return httpx.Response(200, json={"timezone": zone, "days": DAYS, "recalls_since": DAYS[0], "agents": list(agents)})


def letter(sql, account, sender, to, at):
    sql.execute(
        "insert into app.inbox_messages (account_id, from_agent, to_agent, body, created_at) values (%s, %s, %s, 'b', %s)",
        (account, sender, to, at),
    )


def agent(sql, account, name, **values):
    row = {"account_id": account, "name": name, **values}
    marks = ", ".join(["%s"] * len(row))
    sql.execute(f"insert into app.agents ({', '.join(row)}) values ({marks})", tuple(row.values()))


async def test_the_table_and_the_letters_are_added(client, make, sql, mock):
    owner, other = make.account(), make.account("friend")
    agent(sql, owner, "laptop", tool="claude-code", last_seen_at="2026-12-31T01:00:00Z")
    agent(sql, owner, "home-server")
    agent(sql, owner, "retired-quiet", retired_at="2026-12-01T00:00:00Z")
    agent(sql, owner, "retired-writer", retired_at="2026-12-31T00:00:00Z")
    letter(sql, owner, "laptop", "home-server", "2026-12-30T14:59:00Z")  # 23:59 in Seoul
    letter(sql, owner, "laptop", "home-server", "2026-12-30T15:01:00Z")  # the next day there
    letter(sql, owner, "me", "laptop", "2026-12-31T00:00:00Z")
    letter(sql, owner, "retired-writer", "laptop", "2026-12-31T00:00:00Z")
    letter(sql, owner, "laptop", "home-server", "2026-12-29T14:59:00Z")  # before the days
    letter(sql, other, "laptop", "home-server", "2026-12-31T00:00:00Z")
    mock.get(MEM).mock(return_value=answer(trace("laptop", recalls=[3, 4], recalls_auto=5), trace(None, recalls=[1, 0])))

    r = await client.get("/api/usage/agents?days=2", headers=await make.login(owner))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert (body["timezone"], body["days"], body["recalls_since"]) == ("Asia/Seoul", DAYS, DAYS[0])
    assert [a["agent"] for a in body["agents"]] == ["laptop", None, "home-server", "retired-writer"]
    laptop, nameless, quiet, writer = body["agents"]
    assert laptop["recalls"] == [3, 4] and laptop["recalls_auto"] == 5 and laptop["letters"] == [1, 1]
    assert laptop["tool"] == "claude-code" and laptop["last_seen_at"].startswith("2026-12-31T01:00:00")
    assert nameless["letters"] == [0, 0] and nameless["tool"] is None
    assert quiet == {**trace("home-server"), "letters": [0, 0], "tool": None, "last_seen_at": None, "retired": False}
    assert writer["retired"] and writer["letters"] == [0, 1]
    assert body["letters"] == [
        {"from_agent": "laptop", "to_agent": "home-server", "n": 2},
        {"from_agent": "me", "to_agent": "laptop", "n": 1},
        {"from_agent": "retired-writer", "to_agent": "laptop", "n": 1},
    ]


async def test_only_admins_and_only_a_good_answer(client, make, mock):
    route = mock.get(MEM).mock(return_value=answer())
    member = await make.login(make.account("friend", "member"))
    assert (await client.get("/api/usage/agents", headers=member)).status_code == 403
    h = await make.login(make.account())
    assert (await client.get("/api/usage/agents?days=0", headers=h)).status_code == 422
    assert (await client.get("/api/usage/agents?days=7", headers=h)).json()["agents"] == []
    assert route.calls.last.request.url.params["days"] == "7"
    mock.get(MEM).mock(return_value=httpx.Response(200, json={"agents": []}))
    assert (await client.get("/api/usage/agents", headers=h)).status_code == 502
    mock.get(MEM).mock(return_value=httpx.Response(404, json={"detail": "Not Found"}))  # an older memory
    assert (await client.get("/api/usage/agents", headers=h)).status_code == 502


async def test_a_database_that_is_down_is_a_503_not_a_crash(client, make, mock, monkeypatch):
    mock.get(MEM).mock(return_value=answer())
    h = await make.login(make.account())

    async def down(*a, **k):
        raise StoreUnavailable("down")

    # Both reads of the gather: one left running would hold its lock while the next test truncates.
    monkeypatch.setattr(agents, "list_agents", down)
    monkeypatch.setattr(client.app.state.inbox_store, "letters_by_day", down)
    r = await client.get("/api/usage/agents", headers=h)
    assert r.status_code == 503 and r.headers["retry-after"] == "30"
    assert r.json() == {"detail": "저장소에 연결할 수 없습니다"}
