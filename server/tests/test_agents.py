"""The agent a request is: X-Agent-Id, tokens pinned to a name, app.agents and its switch (real DB)."""

import asyncio
import json

import httpx
import pytest
import respx
from tests.conftest import bearer

from folio_server.agents import repo as agents_repo
from folio_server.agents.service import Agents
from folio_server.agents.tools import LOOKS_AT_QUESTIONS, LOOKS_WHEN_ASKED, WAKES_ITSELF
from folio_server.auth.tokens import hash_token
from folio_server.shared.errors import StoreUnavailable

BOOK = "/mcp/inbox/agents"
CARDS = "/api/inbox/agents"
BRIEF = "/memory/api/memory/brief"
MEM = "http://memory.test/api/memory"


@pytest.fixture
def owner(make):
    return make.account("owner", "admin")


@pytest.fixture
async def web(make, owner):
    return await make.login(owner)


@pytest.fixture
def free(make, owner):
    """A token that is not pinned to an agent."""
    return make.token(owner, name="desk")


@pytest.fixture
def pinned(make, owner):
    return make.token(owner, agent="home-server", name="closet")


@pytest.fixture
def memory():
    with respx.mock(assert_all_called=False) as m:
        yield m.get(f"{MEM}/brief").mock(return_value=httpx.Response(200, json={}))


def as_agent(token: str, name: str | None = None, tool: str | None = None) -> dict[str, str]:
    said = {} if name is None else {"X-Agent-Id": name}
    return {**bearer(token), **said, **({} if tool is None else {"X-Agent-Tool": tool})}


def table(sql) -> list[str]:
    return [r[0] for r in sql.execute('select name from app.agents order by name collate "C"').fetchall()]


async def book(client, headers) -> list[str]:
    r = await client.get(BOOK, headers=headers)
    assert r.status_code == 200, r.text
    return [a["name"] for a in r.json()["agents"]]


async def cards(client, web) -> dict[str, dict]:
    return {a["name"]: a for a in (await client.get(CARDS, headers=web)).json()["agents"]}


# ---------- which agent a request is ----------


async def test_a_said_name_is_the_agent_and_is_added_once(client, sql, free):
    for _ in range(2):
        r = await client.get(BOOK, headers=as_agent(free, " laptop "))
        assert r.status_code == 200 and r.json()["you"] == "laptop"
        assert [(a["name"], a["is_you"]) for a in r.json()["agents"]] == [("laptop", True)]
    assert table(sql) == ["laptop"]


@pytest.mark.parametrize("said", [None, "", "   "])
async def test_no_name_has_no_inbox_but_keeps_memory(client, sql, free, memory, said):
    r = await client.get("/mcp/inbox", headers=as_agent(free, said))
    assert r.status_code == 403
    assert r.json()["detail"] == (
        "에이전트 이름을 정해 주세요. 우편함은 이름을 밝힌 요청만 쓸 수 있습니다. "
        "플러그인과 명령줄은 설정의 agent(set-agent <이름>)에, 직접 부를 때는 머리글 X-Agent-Id에 적습니다"
    )
    assert (await client.get(BRIEF, headers=as_agent(free, said))).status_code == 200
    assert "x-folio-agent" not in memory.calls.last.request.headers
    assert table(sql) == []


@pytest.mark.parametrize("said", [None, "  ", "home-server"])
async def test_a_pinned_token_is_its_own_agent(client, pinned, memory, said):
    assert (await client.get(BOOK, headers=as_agent(pinned, said))).json()["you"] == "home-server"
    assert (await client.get(BRIEF, headers=as_agent(pinned, said))).status_code == 200
    assert memory.calls.last.request.headers["x-folio-agent"] == "home-server"


async def test_a_pinned_token_refuses_another_name(client, sql, pinned, memory):
    for path in (BOOK, BRIEF, "/mcp/connector"):
        r = await client.get(path, headers=as_agent(pinned, "laptop"))
        assert r.status_code == 403, path
        assert r.json()["detail"] == (
            "이 토큰은 에이전트 'home-server'로 고정되어 있어 'laptop'(으)로 쓸 수 없습니다. "
            "설정의 에이전트 이름을 'home-server'로 맞추거나 지워 주세요"
        )
    assert not memory.called and table(sql) == ["home-server"]


@pytest.mark.parametrize("said", ["Laptop", "my laptop", "a" * 41, "-laptop", "me", "shared"])
async def test_a_misshapen_or_reserved_name_is_422(client, sql, free, memory, said):
    for path in (BOOK, BRIEF, "/mcp/connector"):
        r = await client.get(path, headers=as_agent(free, said))
        assert r.status_code == 422, path
        assert r.json()["detail"].startswith("에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다")
    assert not memory.called and table(sql) == []


@pytest.mark.parametrize("says", [("home-server", "laptop"), ("laptop", "home-server")])
async def test_two_different_names_in_one_request_are_422(client, sql, free, pinned, memory, says):
    for token in (free, pinned):
        headers = [*bearer(token).items(), *(("X-Agent-Id", n) for n in says)]
        for path in (BOOK, BRIEF):
            r = await client.get(path, headers=headers)
            assert r.status_code == 422, path
            assert r.json()["detail"] == "머리글 X-Agent-Id가 서로 다른 값으로 여러 번 왔습니다. 에이전트 이름은 하나만 보내 주세요"
    assert not memory.called and table(sql) == ["home-server"]


async def test_the_same_name_said_twice_is_one_name(client, free):
    headers = [*bearer(free).items(), ("X-Agent-Id", "laptop"), ("X-Agent-Id", " laptop "), ("X-Agent-Id", "")]
    r = await client.get(BOOK, headers=headers)
    assert r.status_code == 200 and r.json()["you"] == "laptop"


async def test_a_40_letter_name_is_fine(client, sql, free):
    assert (await client.get(BOOK, headers=as_agent(free, "a" * 40))).status_code == 200


async def test_an_older_pinned_name_of_any_shape_keeps_working(client, make, sql, owner, memory):
    """Names were not checked before. A pinned name with no row yet gets one, but the owner's `me` is no agent."""
    old, me = make.token(owner, agent="Research Bot"), make.token(owner, agent="me")
    sql.execute("delete from app.agents")
    for said in (None, "Research Bot"):
        assert (await client.get(BOOK, headers=as_agent(old, said))).json()["you"] == "Research Bot"
    assert (await client.get(BOOK, headers=as_agent(me))).status_code == 403
    assert (await client.get(BRIEF, headers=as_agent(me))).status_code == 200
    assert table(sql) == ["Research Bot"]


async def test_memory_hears_only_the_settled_name(client, free, memory):
    r = await client.get(BRIEF, headers={**as_agent(free, "laptop"), "X-Folio-Agent": "research-bot"})
    assert r.status_code == 200
    assert memory.calls.last.request.headers.get_list("x-folio-agent") == ["laptop"]


async def test_a_jobs_token_never_says_who_it_is(client, make, sql, owner):
    token = make.token(owner, agent="home-server", scopes=("jobs:report",))
    for said in ("laptop", "Not A Name"):
        r = await client.post("/api/jobs/folio-backup/runs", json={"host": "server1"}, headers=as_agent(token, said))
        assert r.status_code == 201, r.text
    assert table(sql) == []


async def test_two_tokens_that_say_one_name_share_its_inbox(client, make, owner, free):
    other = make.token(owner, name="phone")
    await client.get(BOOK, headers=as_agent(free, "laptop"))
    sent = await client.post("/mcp/inbox", json={"to": "laptop", "body": "안녕"}, headers=as_agent(other, "research-bot"))
    assert sent.status_code == 201
    for token in (free, other):
        letters = (await client.get("/mcp/inbox", headers=as_agent(token, "laptop"))).json()["messages"]
        assert [m["id"] for m in letters] == [sent.json()["id"]]


async def test_accounts_have_their_own_agents(client, make, web, free):
    stranger = make.account("friend", "member")
    theirs = make.token(stranger)
    await client.get(BOOK, headers=as_agent(free, "laptop"))
    assert await book(client, as_agent(theirs, "research-bot")) == ["research-bot"]
    assert (await client.post(f"{CARDS}/research-bot/retire", headers=web)).status_code == 404
    assert (await client.post(f"{CARDS}/laptop/retire", headers=web)).status_code == 200
    assert (await client.get(BOOK, headers=as_agent(theirs, "laptop"))).status_code == 200


async def test_store_down_while_settling_the_name_is_503(client, free, monkeypatch):
    async def down(*a, **k):
        raise StoreUnavailable("down")

    monkeypatch.setattr(agents_repo, "find", down)
    r = await client.get(BOOK, headers=as_agent(free, "laptop"))
    assert r.status_code == 503 and r.headers["retry-after"] == "30"


# ---------- adding names: at once, and up to a limit ----------


async def test_the_same_new_name_twice_at_once_is_one_row(client, sql, free, pinned):
    sql.execute("delete from app.agents")
    asked = [as_agent(free, "laptop")] * 4 + [as_agent(pinned)] * 4
    answers = await asyncio.gather(*(client.get(BOOK, headers=h) for h in asked))
    assert [r.status_code for r in answers] == [200] * 8
    assert table(sql) == ["home-server", "laptop"]


def fill(sql, account_id: str, n: int) -> None:
    sql.execute("insert into app.agents (account_id, name) select %s, 'bot-' || i from generate_series(1, %s) i", (account_id, n))


async def test_the_501st_name_is_refused_but_a_pinned_one_is_not(client, make, sql, owner, free):
    fill(sql, owner, 499)
    assert (await client.get(BOOK, headers=as_agent(free, "laptop"))).status_code == 200  # the 500th
    r = await client.get(BOOK, headers=as_agent(free, "research-bot"))
    assert r.status_code == 403
    assert r.json()["detail"] == "에이전트가 500개를 넘었습니다. 안 쓰는 이름을 밝히고 있지 않은지 확인해 주세요"
    assert (await client.get(BOOK, headers=as_agent(free, "bot-7"))).status_code == 200  # a name already there
    pinned = make.token(owner, agent="home-server")
    sql.execute("delete from app.agents where name = 'home-server'")
    assert (await client.get(BOOK, headers=as_agent(pinned))).json()["you"] == "home-server"
    assert len(table(sql)) == 501


async def test_another_accounts_agents_do_not_fill_the_limit(client, make, sql, owner, free):
    fill(sql, owner, 500)
    assert (await client.get(BOOK, headers=as_agent(free, "laptop"))).status_code == 403
    theirs = make.token(make.account("friend", "member"))
    assert (await client.get(BOOK, headers=as_agent(theirs, "laptop"))).status_code == 200


async def test_new_names_at_once_do_not_pass_the_limit(client, sql, owner, free):
    fill(sql, owner, 498)
    answers = await asyncio.gather(*(client.get(BOOK, headers=as_agent(free, f"laptop-{i}")) for i in range(6)))
    assert sorted(r.status_code for r in answers) == [200, 200, 403, 403, 403, 403]
    assert len(table(sql)) == 500


# ---------- off and on ----------


async def test_retire_and_restore(client, web, free, pinned, memory):
    asker, laptop = as_agent(pinned), as_agent(free, "laptop")
    await client.get(BOOK, headers=laptop)
    letter = {"to": "laptop", "body": "안녕"}
    assert (await client.post("/mcp/inbox", json=letter, headers=asker)).status_code == 201

    r = await client.post(f"{CARDS}/laptop/retire", headers=web)
    assert r.status_code == 200 and r.json() == {"name": "laptop", "retired": True}
    assert await book(client, asker) == ["home-server"]
    unknown = await client.post("/mcp/inbox", json={**letter, "to": "nobody"}, headers=asker)
    refused = await client.post("/mcp/inbox", json=letter, headers=asker)
    assert refused.status_code == unknown.status_code == 404
    assert unknown.json()["detail"] == "'nobody' 에이전트가 없습니다. 보낼 수 있는 곳: home-server"
    assert refused.json()["detail"] == (
        "'laptop'은(는) 꺼 둔 에이전트입니다. folio 웹의 우편함에서 다시 켤 수 있습니다. 보낼 수 있는 곳: home-server"
    )
    memory.calls.reset()
    for path in ("/mcp/inbox", BRIEF, "/mcp/connector"):
        r = await client.get(path, headers=laptop)
        assert r.status_code == 403, path
        assert r.json()["detail"] == "'laptop'은(는) 꺼 둔 에이전트입니다. folio 웹의 우편함에서 다시 켤 수 있습니다"
    assert not memory.called
    shown = await cards(client, web)
    assert (shown["laptop"]["retired"], shown["laptop"]["unread"]) == (True, 1)
    assert shown["home-server"]["retired"] is False
    hook = await client.put("/api/inbox/webhooks/laptop", json={"url": "http://100.64.0.20/in"}, headers=web)
    assert hook.status_code == 404

    r = await client.post(f"{CARDS}/laptop/restore", headers=web)
    assert r.status_code == 200 and r.json() == {"name": "laptop", "retired": False}
    assert await book(client, asker) == ["home-server", "laptop"]
    assert (await client.post("/mcp/inbox", json=letter, headers=asker)).status_code == 201
    assert len((await client.get("/mcp/inbox", headers=laptop)).json()["messages"]) == 2
    assert (await client.get(BRIEF, headers=laptop)).status_code == 200
    assert (await cards(client, web))["laptop"]["retired"] is False


async def test_a_retired_pinned_name_is_refused_too(client, web, pinned, memory):
    await client.post(f"{CARDS}/home-server/retire", headers=web)
    assert (await client.get("/mcp/inbox", headers=as_agent(pinned))).status_code == 403
    assert (await client.get(BRIEF, headers=as_agent(pinned))).status_code == 403 and not memory.called


async def test_a_request_that_overlaps_a_switch_does_not_keep_the_agent_on(client, web, free, monkeypatch):
    laptop = as_agent(free, "laptop")
    await client.post(CARDS, json={"name": "laptop"}, headers=web)
    read, go, find = asyncio.Event(), asyncio.Event(), agents_repo.find

    async def slow_find(*args):
        row = await find(*args)
        read.set()
        await go.wait()
        return row

    monkeypatch.setattr(agents_repo, "find", slow_find)
    overlapping = asyncio.create_task(client.get(BOOK, headers=laptop))
    await asyncio.wait_for(read.wait(), 10)  # it has read "on" ...
    assert (await client.post(f"{CARDS}/laptop/retire", headers=web)).status_code == 200  # ... and now it is off
    go.set()
    assert (await overlapping).status_code == 200
    assert (await client.get(BOOK, headers=laptop)).status_code == 403


async def test_an_older_name_with_a_slash_can_be_switched(client, make, web, owner, free):
    """Names were not checked before, and the switch is the only way out of the address book."""
    old = make.token(owner, agent="team/research-bot")
    for path, action, status in (
        ("team%2Fresearch-bot", "retire", 403),
        ("team%2Fresearch-bot", "restore", 200),
        ("team/research-bot", "retire", 403),
        ("team/research-bot", "restore", 200),
    ):
        r = await client.post(f"{CARDS}/{path}/{action}", headers=web)
        assert r.status_code == 200 and r.json() == {"name": "team/research-bot", "retired": action == "retire"}
        assert (await client.get(BOOK, headers=as_agent(old))).status_code == status
        assert ("team/research-bot" in await book(client, as_agent(free, "laptop"))) is (action == "restore")


async def test_a_card_says_whether_its_name_is_an_agent(client, make, web, owner, free):
    """A name left only in letters has a card too, but there is nothing to switch off or on."""
    await client.get(BOOK, headers=as_agent(free, "laptop"))
    for name in ("home-server", "research-bot"):  # made ahead, never connected
        assert (await client.post(CARDS, json={"name": name}, headers=web)).status_code == 201
    await client.post(f"{CARDS}/research-bot/retire", headers=web)
    friend = make.account("friend", "member")
    for name in ("their-laptop", "old-laptop"):  # agents of another account only
        await client.get(BOOK, headers=as_agent(make.token(friend), name))
    await client.app.state.inbox_store.send(owner, "old-laptop", "laptop", "안녕", {})

    shown = await cards(client, web)
    assert {name: (c["registered"], c["retired"]) for name, c in shown.items()} == {
        "home-server": (True, False),
        "laptop": (True, False),
        "old-laptop": (False, False),
        "research-bot": (True, True),
    }
    for name, card in shown.items():
        r = await client.post(f"{CARDS}/{name}/retire", headers=web)
        assert r.status_code == (200 if card["registered"] else 404), name
    refused = await client.post(f"{CARDS}/old-laptop/retire", headers=web)
    assert refused.json()["detail"] == (
        "'old-laptop'은(는) 에이전트 목록에 없는 이름이라 끄거나 켤 수 없습니다. 편지에만 남은 이름일 수 있습니다"
    )


async def test_the_tailnet_signal_follows_the_switch(client, web, sql, owner):
    client.app.state.tailnet_signal = {"100.64.0.1": (owner, "home-server"), "100.64.0.2": (owner, "laptop")}
    home, other = {"X-Folio-Tailnet-Src": "100.64.0.1"}, {"X-Folio-Tailnet-Src": "100.64.0.2"}
    assert (await client.get("/mcp/inbox/signal", headers=home)).status_code == 200
    assert table(sql) == []  # looking is not joining
    await client.post(CARDS, json={"name": "home-server"}, headers=web)
    await client.post(f"{CARDS}/home-server/retire", headers=web)
    r = await client.get("/mcp/inbox/signal", headers=home)
    assert r.status_code == 403
    assert r.json()["detail"] == "'home-server'은(는) 꺼 둔 에이전트입니다. folio 웹의 우편함에서 다시 켤 수 있습니다"
    assert (await client.get("/mcp/inbox/signal", headers=other)).status_code == 200
    await client.post(f"{CARDS}/home-server/restore", headers=web)
    assert (await client.get("/mcp/inbox/signal", headers=home)).status_code == 200
    await client.app.state.agents.drain()
    assert sql.execute("select last_seen_at from app.agents").fetchall() == [(None,)]


async def test_a_name_the_signal_looked_up_is_still_added_when_it_connects(client, sql, owner, free):
    client.app.state.tailnet_signal = {"100.64.0.1": (owner, "laptop")}
    assert (await client.get("/mcp/inbox/signal", headers={"X-Folio-Tailnet-Src": "100.64.0.1"})).status_code == 200
    assert (await client.get(BOOK, headers=as_agent(free, "laptop"))).status_code == 200
    assert table(sql) == ["laptop"]


async def test_switching_an_unknown_name_is_404(client, web, sql):
    for action in ("retire", "restore"):
        for name in ("laptop", "team/laptop", "lap%00top"):
            assert (await client.post(f"{CARDS}/{name}/{action}", headers=web)).status_code == 404, name
    assert table(sql) == []


async def test_another_process_follows_a_switch_within_30_seconds(client, sql, free):
    clock = Clock()
    client.app.state.agents = Agents(client.app.state.db, clock=clock)
    laptop = as_agent(free, "laptop")
    assert (await client.get(BOOK, headers=laptop)).status_code == 200
    sql.execute("update app.agents set retired_at = now()")  # the other process did it
    clock.now += 31
    assert (await client.get(BOOK, headers=laptop)).status_code == 403
    await client.app.state.agents.drain()


# ---------- last seen ----------


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_last_seen_is_written_once_a_minute(client, make, sql, owner, web, free):
    clock = Clock()
    agents = client.app.state.agents = Agents(client.app.state.db, clock=clock)
    other = make.token(owner, name="phone")

    async def ask(token, tool):
        assert (await client.get(BOOK, headers=as_agent(token, "laptop", tool))).status_code == 200
        await agents.drain()
        return sql.execute(
            "select a.last_seen_at, t.name, a.tool from app.agents a join app.api_tokens t on t.id = a.last_token_id where a.name = 'laptop'"
        ).fetchone()

    first = await ask(free, "codex")
    assert first[0] is not None and first[1:] == ("desk", "codex")
    clock.now += 59
    assert await ask(other, "hermes") == first
    clock.now += 2
    second = await ask(other, "Not A Tool")  # ignored, not refused
    assert second[0] > first[0] and second[1:] == ("phone", "codex")
    clock.now += 61
    assert (await ask(other, "hermes"))[2] == "hermes"

    sql.execute("update app.api_tokens set revoked_at = now() where token_hash = %s", (hash_token(other),))
    card = (await cards(client, web))["laptop"]
    assert (card["tool"], card["last_token"], card["token_count"]) == ("hermes", "phone", 0)
    assert card["last_seen_at"] is not None and card["last_used_at"] == card["last_seen_at"]


async def test_the_command_line_does_not_hide_the_program(client, sql, free):
    clock = Clock()
    agents = client.app.state.agents = Agents(client.app.state.db, clock=clock)
    seen = []
    for tool in ("cli", "mcp", "claude-code", "cli", "mcp", "codex"):
        assert (await client.get(BOOK, headers=as_agent(free, "laptop", tool))).status_code == 200
        await agents.drain()
        seen.append(sql.execute("select tool from app.agents where name = 'laptop'").fetchone()[0])
        clock.now += 61
    assert seen == ["cli", "mcp", "claude-code", "claude-code", "claude-code", "codex"]


async def test_last_seen_is_kept_per_account(client, make, sql, owner, free):
    """Two accounts with an agent of the same name, within the same minute: each row tells its own story."""
    friend = make.account("friend", "member")
    theirs = make.token(friend, name="phone")
    for token, tool in ((free, "codex"), (theirs, "hermes")):
        assert (await client.get(BOOK, headers=as_agent(token, "laptop", tool))).status_code == 200
        await client.app.state.agents.drain()
    rows = sql.execute(
        "select a.account_id::text, a.tool, t.name from app.agents a join app.api_tokens t on t.id = a.last_token_id"
        " where a.name = 'laptop' and a.last_seen_at is not null"
    ).fetchall()
    assert set(rows) == {(owner, "codex", "desk"), (friend, "hermes", "phone")}


async def test_a_failed_last_seen_write_does_not_fail_the_request(client, free, monkeypatch):
    async def down(*a, **k):
        raise StoreUnavailable("down")

    monkeypatch.setattr(agents_repo, "touch", down)
    assert (await client.get(BOOK, headers=as_agent(free, "laptop"))).status_code == 200
    await client.app.state.agents.drain()


# ---------- how soon a letter is seen ----------


@pytest.mark.parametrize("how", ["it has read one", "it said so"])
async def test_the_address_book_tells_how_soon_each_program_sees_a_letter(client, web, free, how):
    speeds = {
        "claude-code": "몇 초 안에 (에이전트가 확인하는 주기마다)",
        "codex": "다음 질문 때 (쉬는 동안에는 보지 못함)",
        "antigravity": "다음 질문 때 (쉬는 동안에는 보지 못함)",
        "kimi": "우편함을 열어 볼 때 (새 편지를 알려 주지 않음)",
        "some-program": "몇 초 안에 (에이전트가 확인하는 주기마다)",
    }
    for tool in speeds:
        h = as_agent(free, f"on-{tool}", tool)
        await client.get(BOOK, headers=h)
        if how == "it said so":
            assert (await client.put("/mcp/inbox/me", json={"receives": "pull"}, headers=h)).status_code == 200
            continue
        sent = await client.post("/mcp/inbox", json={"to": f"on-{tool}", "body": "안녕"}, headers=as_agent(free, "laptop"))
        assert (await client.post("/mcp/inbox/read", json={"up_to": sent.json()["id"]}, headers=h)).json() == {"marked": 1}
    await client.app.state.agents.drain()
    listed = {a["name"]: a for a in (await client.get(BOOK, headers=as_agent(free, "laptop"))).json()["agents"]}
    shown = await cards(client, web)
    for tool, speed in speeds.items():
        for entry in (listed[f"on-{tool}"], shown[f"on-{tool}"]):
            assert (entry["receives"], entry["reply_speed"]) == ("pull", speed), tool


def test_every_program_with_hooks_has_its_place():
    """A program added to the SDK must be placed here too, or the address book would promise seconds for it."""
    from folio_memory.hooks import INBOX_EVENTS

    assert set(INBOX_EVENTS) == WAKES_ITSELF | LOOKS_AT_QUESTIONS | LOOKS_WHEN_ASKED
    assert {tool for tool, events in INBOX_EVENTS.items() if not events} == LOOKS_WHEN_ASKED


@pytest.mark.parametrize("tool", ["claude-code", "codex", "kimi"])
async def test_a_program_alone_does_not_promise_that_letters_are_seen(client, web, free, tool):
    await client.get(BOOK, headers=as_agent(free, "laptop", tool))
    await client.app.state.agents.drain()
    assert (await cards(client, web))["laptop"]["reply_speed"] == "알 수 없음"
    with respx.mock:
        hook = await client.put("/api/inbox/webhooks/laptop", json={"url": "http://100.64.0.20/in"}, headers=web)
    assert hook.status_code == 200
    assert (await cards(client, web))["laptop"]["reply_speed"].startswith("즉시")


# ---------- made ahead, and pinned tokens ----------


async def test_make_an_agent_ahead(client, web, sql, free):
    r = await client.post(CARDS, json={"name": " laptop "}, headers=web)
    assert r.status_code == 201 and r.json() == {"name": "laptop", "retired": False}
    assert await book(client, as_agent(free, "research-bot")) == ["laptop", "research-bot"]
    assert (await client.post(CARDS, json={"name": "laptop"}, headers=web)).status_code == 409
    for bad in ("Laptop", "me", "shared", "", "a" * 41):
        assert (await client.post(CARDS, json={"name": bad}, headers=web)).status_code == 422, bad
    assert table(sql) == ["laptop", "research-bot"]


async def test_the_owners_routes_are_for_a_signed_in_browser(client, sql, pinned):
    for headers in ({}, bearer(pinned)):
        assert (await client.post(CARDS, json={"name": "laptop"}, headers=headers)).status_code == 401
        for action in ("retire", "restore"):
            assert (await client.post(f"{CARDS}/home-server/{action}", headers=headers)).status_code == 401
    assert sql.execute("select name, retired_at from app.agents").fetchall() == [("home-server", None)]


async def test_a_token_is_pinned_only_to_a_good_name(client, web, sql):
    for bad in ("Laptop", "my laptop", "a" * 41, "a" * 200, "me", "shared"):
        r = await client.post("/api/tokens", json={"name": "t", "agent": bad}, headers=web)
        assert r.status_code == 422, bad
        assert "에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다" in r.json()["detail"][0]["msg"], bad
    assert sql.execute("select count(*) from app.api_tokens").fetchone()[0] == 0 and table(sql) == []


async def test_a_new_pinned_token_is_in_the_address_book_at_once(client, web, free):
    r = await client.post("/api/tokens", json={"name": "t", "agent": "home-server"}, headers=web)
    assert r.status_code == 201 and r.json()["agent"] == "home-server"
    assert await book(client, as_agent(free, "laptop")) == ["home-server", "laptop"]
    card = (await cards(client, web))["home-server"]
    assert (card["token_count"], card["last_seen_at"], card["last_token"]) == (1, None, None)


async def test_a_token_that_only_reports_jobs_is_not_pinned(client, web, sql):
    jobs = {"name": "t", "scopes": ["jobs:report"]}
    r = await client.post("/api/tokens", json={**jobs, "agent": "home-server"}, headers=web)
    assert r.status_code == 422
    assert "작업 보고만 하는 토큰에는 에이전트를 고정할 수 없습니다" in r.json()["detail"][0]["msg"]
    assert sql.execute("select count(*) from app.api_tokens").fetchone()[0] == 0 and table(sql) == []
    for body in (jobs, {**jobs, "agent": "  "}, {**jobs, "agent": "home-server", "scopes": ["memory", "jobs:report"]}):
        assert (await client.post("/api/tokens", json=body, headers=web)).status_code == 201, body
    assert table(sql) == ["home-server"]


async def test_a_token_is_not_pinned_to_a_retired_agent(client, web, sql):
    await client.post(CARDS, json={"name": "laptop"}, headers=web)
    await client.post(f"{CARDS}/laptop/retire", headers=web)
    r = await client.post("/api/tokens", json={"name": "t", "agent": "laptop"}, headers=web)
    assert r.status_code == 409
    assert r.json()["detail"] == "'laptop'은(는) 꺼 둔 에이전트입니다. 먼저 다시 켜 주세요"
    assert sql.execute("select count(*) from app.api_tokens").fetchone()[0] == 0


async def test_an_agent_outlives_its_token(client, web, free):
    token = (await client.post("/api/tokens", json={"name": "t", "agent": "home-server"}, headers=web)).json()
    assert (await client.delete(f"/api/tokens/{token['id']}", headers=web)).status_code == 204
    assert (await client.get(BOOK, headers=as_agent(token["token"]))).status_code == 401
    assert await book(client, as_agent(free, "laptop")) == ["home-server", "laptop"]
    assert (await cards(client, web))["home-server"]["token_count"] == 0


# ---------- the cloud connector ----------


async def _tool(client, headers, name: str, args: dict) -> dict:
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
    r = await client.post("/mcp/connector", json=msg, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["result"]


async def test_the_connector_works_as_the_said_agent(client, free):
    with respx.mock() as m:
        brief = m.put(f"{MEM}/brief").respond(200, json={"status": "applied", "brief_version": 1})
        episodes = m.post(f"{MEM}/episodes").respond(200, json={"id": 1})
        edit = {"body": "- 짧게 답한다", "base_version": 0}
        res = await _tool(client, as_agent(free, "laptop"), "update_brief", edit)
        assert res["content"][0]["text"] == "Updated laptop's part (version 1)."
        sent = brief.calls.last.request
        assert json.loads(sent.content)["scope"] == "laptop" and sent.headers["x-folio-agent"] == "laptop"

        await _tool(client, as_agent(free, "laptop"), "add_memory", {"text": "표를 좋아한다"})
        sent = episodes.calls.last.request
        assert json.loads(sent.content)["agent"] == "claude-connector" and sent.headers["x-folio-agent"] == "laptop"

        nameless = await _tool(client, as_agent(free), "update_brief", edit)
        assert nameless["isError"] and "did not say its agent name" in nameless["content"][0]["text"]
        assert brief.call_count == 1
