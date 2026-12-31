"""The agent inbox: letters between agents, webhooks, the address book and the web view (real DB)."""

import asyncio
import base64
import hashlib
import hmac
import json

import httpx
import pytest
import respx

from folio_server.inbox import webhooks as inbox
from folio_server.inbox.repo import InboxStore
from folio_server.inbox.router import rules_for
from folio_server.shared.errors import StoreUnavailable


class Box:
    """One account (owner, admin) with tokens pinned to agents, another account with its own research-bot, and the owner's browser."""

    def __init__(self, make, sql):
        self.make, self.sql = make, sql
        self.acc = make.account("owner", "admin")
        self.other = make.account("other", "member")
        self.tokens = {
            "tok-claude": make.token(self.acc, agent="claude-code"),
            "tok-bot": make.token(self.acc, agent="research-bot"),
            "tok-home": make.token(self.acc, agent="home-server"),
            "tok-noname": make.token(self.acc),
            "tok-jobs": make.token(self.acc, agent="uploader", scopes=("jobs:report",)),
            "tok-other": make.token(self.other, agent="research-bot"),
        }
        self.web: dict[str, str] = {}

    def h(self, name: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens[name]}"}

    def rows(self) -> list[dict]:
        cur = self.sql.execute("select id, from_agent, to_agent, body, read_at, read_via from app.inbox_messages order by id")
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]

    def hooks(self) -> dict:
        return {(str(a), g): u for a, g, u in self.sql.execute("select account_id, agent, url from app.inbox_webhooks").fetchall()}

    def deliveries(self) -> list[tuple]:
        return self.sql.execute("select agent, last_status from app.inbox_webhooks where last_delivered_at is not null").fetchall()

    def go_down(self) -> None:
        async def down(*a, **k):
            raise StoreUnavailable("down")

        for name in [n for n in vars(InboxStore) if not n.startswith("_")]:
            self.monkeypatch.setattr(InboxStore, name, down)


@pytest.fixture
async def box(make, sql, monkeypatch):
    b = Box(make, sql)
    b.monkeypatch = monkeypatch
    b.web = await make.login(b.acc)
    return b


async def settle(client):
    """Lets background webhook deliveries finish."""
    tasks = list(client.app.state.background)
    if tasks:
        await asyncio.gather(*tasks)


# ---------- agents send, pull and mark read ----------


async def test_agent_sends_and_receiver_pulls_then_marks_read(client, box):
    r = await client.post("/mcp/inbox", json={"to": "research-bot", "body": "안녕", "payload": {"k": 1}}, headers=box.h("tok-claude"))
    assert r.status_code == 201
    sent = r.json()
    assert sent["from_agent"] == "claude-code" and sent["to_agent"] == "research-bot"
    assert sent["payload"] == {"k": 1} and sent["read_at"] is None

    r = await client.get("/mcp/inbox", headers=box.h("tok-bot"))
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    assert [m["body"] for m in r.json()["messages"]] == ["안녕"]
    assert r.json()["has_more"] is False

    r = await client.post("/mcp/inbox/read", json={"up_to": sent["id"]}, headers=box.h("tok-bot"))
    assert r.json() == {"marked": 1}
    assert box.rows()[0]["read_via"] == "pull"
    assert (await client.get("/mcp/inbox", headers=box.h("tok-bot"))).json()["messages"] == []


# ---------- signal (Tailscale source, no token) ----------

SIG = "100.64.0.1"


def _signal_on(client, box):
    client.app.state.tailnet_signal = {SIG: (box.acc, "research-bot")}


async def test_signal_returns_count_and_newest_without_bodies(client, box):
    _signal_on(client, box)
    await client.post("/mcp/inbox", json={"to": "research-bot", "body": "첫 편지"}, headers=box.h("tok-claude"))
    r2 = await client.post("/mcp/inbox", json={"to": "research-bot", "body": "둘째 비밀 편지"}, headers=box.h("tok-home"))
    newest_id = r2.json()["id"]

    r = await client.get("/mcp/inbox/signal", headers={"X-Folio-Tailnet-Src": SIG})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["count"] == 2
    assert body["latest_id"] == newest_id
    assert body["sender"] == "home-server"
    assert body["time"] is not None
    # The signal must never carry letter contents.
    assert "둘째 비밀 편지" not in r.text and "body" not in body and "messages" not in body


async def test_signal_empty_inbox(client, box):
    _signal_on(client, box)
    r = await client.get("/mcp/inbox/signal", headers={"X-Folio-Tailnet-Src": SIG})
    assert r.status_code == 200
    assert r.json() == {"count": 0, "latest_id": None, "sender": None, "time": None}


async def test_signal_rejects_missing_header(client, box):
    _signal_on(client, box)
    r = await client.get("/mcp/inbox/signal")
    assert r.status_code == 403


async def test_signal_rejects_unknown_source(client, box):
    _signal_on(client, box)
    r = await client.get("/mcp/inbox/signal", headers={"X-Folio-Tailnet-Src": "100.64.0.9"})
    assert r.status_code == 403


async def test_signal_off_when_map_empty(client, box):
    # Default app has no tailnet_signal entries: every source is refused.
    r = await client.get("/mcp/inbox/signal", headers={"X-Folio-Tailnet-Src": SIG})
    assert r.status_code == 403


async def test_signal_is_fenced_to_its_account(client, box):
    # The source maps to ACC/research-bot; letters to OTHER's research-bot must not show in ACC's signal.
    _signal_on(client, box)
    await client.post("/mcp/inbox", json={"to": "research-bot", "body": "타계정"}, headers=box.h("tok-other"))
    r = await client.get("/mcp/inbox/signal", headers={"X-Folio-Tailnet-Src": SIG})
    assert r.json()["count"] == 0


async def test_pull_is_oldest_first_and_says_when_more_wait(client, box):
    for i in range(3):
        await client.post("/mcp/inbox", json={"to": "research-bot", "body": f"{i}"}, headers=box.h("tok-claude"))
    r = await client.get("/mcp/inbox?limit=2", headers=box.h("tok-bot"))
    assert [m["body"] for m in r.json()["messages"]] == ["0", "1"]
    assert r.json()["has_more"] is True


async def test_mark_read_only_touches_own_letters_up_to_the_number(client, box):
    await client.post("/mcp/inbox", json={"to": "research-bot", "body": "a"}, headers=box.h("tok-claude"))
    await client.post("/mcp/inbox", json={"to": "home-server", "body": "b"}, headers=box.h("tok-claude"))
    await client.post("/mcp/inbox", json={"to": "research-bot", "body": "c"}, headers=box.h("tok-claude"))
    r = await client.post("/mcp/inbox/read", json={"up_to": 2}, headers=box.h("tok-bot"))
    assert r.json() == {"marked": 1}
    assert [bool(r["read_at"]) for r in box.rows()] == [True, False, False]


async def test_unknown_receiver_is_404_and_names_who_can_be_written_to(client, box):
    r = await client.post("/mcp/inbox", json={"to": "nobody", "body": "x"}, headers=box.h("tok-claude"))
    assert r.status_code == 404
    assert "nobody" in r.json()["detail"] and "research-bot" in r.json()["detail"]
    assert box.rows() == []


async def test_accounts_do_not_see_each_others_letters(client, box):
    await client.post("/mcp/inbox", json={"to": "research-bot", "body": "a1 only"}, headers=box.h("tok-claude"))
    r = await client.get("/mcp/inbox", headers=box.h("tok-other"))
    assert r.json()["messages"] == []
    r = await client.post("/mcp/inbox/read", json={"up_to": 1}, headers=box.h("tok-other"))
    assert r.json() == {"marked": 0}


@pytest.mark.parametrize("token", ["tok-noname"])
async def test_requests_without_an_agent_name_are_refused(client, box, token):
    r = await client.get("/mcp/inbox", headers=box.h(token))
    assert r.status_code == 403
    assert "에이전트 이름" in r.json()["detail"]


async def test_token_without_memory_scope_is_refused(client, box):
    r = await client.get("/mcp/inbox", headers=box.h("tok-jobs"))
    assert r.status_code == 403


async def test_no_token_is_401(client, box):
    assert (await client.get("/mcp/inbox")).status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"to": "research-bot", "body": ""},
        {"to": "research-bot", "body": "   "},
        {"to": "research-bot", "body": "x" * 16001},
        {"to": "", "body": "x"},
        {"to": "research-bot", "body": "x", "payload": {"big": "y" * 40000}},
    ],
)
async def test_bad_letters_are_422(client, box, body):
    r = await client.post("/mcp/inbox", json=body, headers=box.h("tok-claude"))
    assert r.status_code == 422
    assert box.rows() == []


async def test_store_down_is_503(client, box):
    box.go_down()
    r = await client.get("/mcp/inbox", headers=box.h("tok-bot"))
    assert r.status_code == 503 and r.headers["retry-after"] == "30"


# ---------- webhooks ----------


PUBLIC_IP = "192.0.2.10"


@pytest.fixture
def public_dns(monkeypatch):
    """Every name resolves to one public address; posts go to that address, not the name."""
    import ipaddress

    async def resolve(url, allow_tailnet):
        return ipaddress.ip_address(PUBLIC_IP)

    monkeypatch.setattr(inbox, "resolve_target", resolve)


def verify(secret, request):
    key = base64.b64decode(secret.removeprefix("whsec_"))
    signed = f"{request.headers['webhook-id']}.{request.headers['webhook-timestamp']}.".encode() + request.content
    expected = "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, request.headers["webhook-signature"])


async def test_webhook_receiver_gets_a_signed_letter_and_it_counts_as_read(client, box, public_dns):
    r = await client.put("/api/inbox/webhooks/home-server", json={"url": "https://home.example/webhooks/folio-inbox"}, headers=box.web)
    assert r.status_code == 200
    secret = r.json()["secret"]
    assert secret.startswith("whsec_")

    with respx.mock(assert_all_called=True) as net:
        route = net.post("https://192.0.2.10/webhooks/folio-inbox").respond(202)
        r = await client.post("/mcp/inbox", json={"to": "home-server", "body": "빨리 봐"}, headers=box.h("tok-claude"))
        assert r.status_code == 201
        await settle(client)
    sent = route.calls.last.request
    assert verify(secret, sent)
    # Connected to the address that was checked, under the original name.
    assert sent.headers["host"] == "home.example"
    assert sent.extensions["sni_hostname"] == "home.example"
    body = json.loads(sent.content)
    assert body["type"] == "folio.inbox.message"
    assert body["message"]["body"] == "빨리 봐" and body["message"]["to_agent"] == "home-server"
    assert box.rows()[0]["read_via"] == "webhook"
    assert box.deliveries() == [("home-server", 202)]


async def test_failed_webhook_leaves_the_letter_unread_for_pulling(client, box, public_dns):
    await client.put("/api/inbox/webhooks/home-server", json={"url": "https://home.example/in"}, headers=box.web)
    with respx.mock() as net:
        net.post("https://192.0.2.10/in").mock(side_effect=httpx.ConnectError("down"))
        await client.post("/mcp/inbox", json={"to": "home-server", "body": "x"}, headers=box.h("tok-claude"))
        await settle(client)
    assert box.rows()[0]["read_at"] is None
    assert box.deliveries() == [("home-server", None)]
    r = await client.get("/mcp/inbox", headers=box.h("tok-home"))
    assert [m["body"] for m in r.json()["messages"]] == ["x"]


async def test_webhook_answering_500_leaves_the_letter_unread(client, box, public_dns):
    await client.put("/api/inbox/webhooks/home-server", json={"url": "https://home.example/in"}, headers=box.web)
    with respx.mock() as net:
        net.post("https://192.0.2.10/in").respond(500)
        await client.post("/mcp/inbox", json={"to": "home-server", "body": "x"}, headers=box.h("tok-claude"))
        await settle(client)
    assert box.rows()[0]["read_at"] is None


async def test_webhook_test_button_reports_the_answer(client, box, public_dns):
    await client.put("/api/inbox/webhooks/home-server", json={"url": "https://home.example/in"}, headers=box.web)
    with respx.mock() as net:
        net.post("https://192.0.2.10/in").respond(200)
        r = await client.post("/api/inbox/webhooks/home-server/test", headers=box.web)
    assert r.json() == {"ok": True, "status": 200, "detail": "받는 쪽이 받았습니다"}


async def test_webhook_for_unknown_agent_or_me_is_refused(client, box, public_dns):
    r = await client.put("/api/inbox/webhooks/nobody", json={"url": "https://x.example"}, headers=box.web)
    assert r.status_code == 404
    r = await client.put("/api/inbox/webhooks/me", json={"url": "https://x.example"}, headers=box.web)
    assert r.status_code == 400


@pytest.mark.parametrize("url", ["ftp://x.example", "https://user:pw@hooks.example.com/", "x.example"])
async def test_webhook_url_must_be_http(client, box, url):
    r = await client.put("/api/inbox/webhooks/home-server", json={"url": url}, headers=box.web)
    assert r.status_code == 400


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/x",
        "http://10.0.0.5/x",
        "http://192.168.0.7/x",
        "http://169.254.169.254/latest",
        "http://[::1]/x",
        "http://172.18.0.2/x",
    ],
)
async def test_webhook_to_inside_addresses_is_refused(client, box, url):
    r = await client.put("/api/inbox/webhooks/home-server", json={"url": url}, headers=box.web)
    assert r.status_code == 400
    assert "내부 주소" in r.json()["detail"]
    assert box.hooks() == {}


@pytest.mark.parametrize("url", ["http://[::127.0.0.1]/x", "http://[64:ff9b::7f00:1]/x", "http://[::ffff:10.0.0.1]/x"])
async def test_ipv6_addresses_hiding_inside_ipv4_are_refused(client, box, url):
    r = await client.put("/api/inbox/webhooks/home-server", json={"url": url}, headers=box.web)
    assert r.status_code == 400


async def test_scheme_in_capitals_is_saved_lowercase(client, box, public_dns):
    r = await client.put("/api/inbox/webhooks/home-server", json={"url": "Https://home.example/in"}, headers=box.web)
    assert r.status_code == 200 and r.json()["url"] == "https://home.example/in"


async def test_tailscale_address_is_for_admins_only(client, box):
    member = box.make.account("friend", "member")
    box.make.token(member, agent="home-server")
    r = await client.put(
        "/api/inbox/webhooks/home-server", json={"url": "http://100.64.0.20:8644/webhooks/folio"}, headers=await box.make.login(member)
    )
    assert r.status_code == 400
    assert "Tailscale" not in r.json()["detail"]


async def test_tailscale_address_is_allowed(client, box):
    r = await client.put("/api/inbox/webhooks/home-server", json={"url": "http://100.64.0.20:8644/webhooks/folio"}, headers=box.web)
    assert r.status_code == 200


async def test_webhook_list_never_shows_the_secret(client, box, public_dns):
    await client.put("/api/inbox/webhooks/home-server", json={"url": "https://home.example/in"}, headers=box.web)
    r = await client.get("/api/inbox/agents", headers=box.web)
    assert "secret" not in json.dumps(r.json())
    home = next(a for a in r.json()["agents"] if a["name"] == "home-server")
    assert home["webhook"]["url"] == "https://home.example/in"


async def test_delete_webhook(client, box, public_dns):
    await client.put("/api/inbox/webhooks/home-server", json={"url": "https://home.example/in"}, headers=box.web)
    assert (await client.delete("/api/inbox/webhooks/home-server", headers=box.web)).status_code == 204
    assert (await client.delete("/api/inbox/webhooks/home-server", headers=box.web)).status_code == 404


# ---------- web ----------


async def test_web_agents_lists_agents_with_counts_and_links_and_no_owner_card(client, box):
    await client.post("/mcp/inbox", json={"to": "research-bot", "body": "a"}, headers=box.h("tok-claude"))
    await client.post("/mcp/inbox", json={"to": "research-bot", "body": "b"}, headers=box.h("tok-claude"))
    await client.app.state.inbox_store.send(box.acc, "me", "home-server", "c", {})  # an old letter from before the owner's card went away
    r = await client.get("/api/inbox/agents", headers=box.web)
    data = r.json()
    assert [a["name"] for a in data["agents"]] == ["claude-code", "home-server", "research-bot"]
    assert not any(a["is_me"] for a in data["agents"])
    bot = next(a for a in data["agents"] if a["name"] == "research-bot")
    assert bot["unread"] == 2 and bot["received"] == 2 and bot["token_count"] == 1
    assert {(link["from"], link["to"], link["count"]) for link in data["links"]} == {
        ("claude-code", "research-bot", 2),
        ("me", "home-server", 1),
    }


async def test_a_name_that_is_only_in_letters_still_shows(client, box):
    await client.app.state.inbox_store.send(box.acc, "claude-code", "old-laptop", "a", {})
    cards = {a["name"]: a for a in (await client.get("/api/inbox/agents", headers=box.web)).json()["agents"]}
    assert list(cards) == ["claude-code", "home-server", "old-laptop", "research-bot"]
    gone = cards["old-laptop"]
    assert (gone["unread"], gone["token_count"], gone["retired"], gone["last_seen_at"]) == (1, 0, False, None)


async def test_web_messages_newest_first_filtered_and_paged(client, box):
    for to in ["research-bot", "home-server", "research-bot"]:
        await client.post("/mcp/inbox", json={"to": to, "body": to}, headers=box.h("tok-claude"))
    r = await client.get("/api/inbox/messages?agent=research-bot", headers=box.web)
    assert [m["id"] for m in r.json()["messages"]] == [3, 1]
    r = await client.get("/api/inbox/messages?limit=2", headers=box.web)
    assert [m["id"] for m in r.json()["messages"]] == [3, 2] and r.json()["has_more"] is True
    r = await client.get("/api/inbox/messages?before=2", headers=box.web)
    assert [m["id"] for m in r.json()["messages"]] == [1]


async def test_web_cannot_write_letters_but_marks_them_read(client, box):
    r = await client.post("/api/inbox/messages", json={"to": "research-bot", "body": "나야"}, headers=box.web)
    assert r.status_code == 405
    r = await client.post("/mcp/inbox", json={"to": "research-bot", "body": "a"}, headers=box.h("tok-claude"))
    r = await client.post(f"/api/inbox/messages/{r.json()['id']}/read", headers=box.web)
    assert r.json()["read_via"] == "web"
    assert (await client.post("/api/inbox/messages/999/read", headers=box.web)).status_code == 404


async def test_web_routes_need_a_session_not_a_token(client, box):
    r = await client.get("/api/inbox/agents", headers=box.h("tok-claude"))
    assert r.status_code == 401


# ---------- address book ----------


async def test_directory_tells_who_you_are_who_else_is_there_and_the_rules(client, box, public_dns):
    await client.put("/api/inbox/webhooks/home-server", json={"url": "https://home.example/hook"}, headers=box.web)
    r = await client.get("/mcp/inbox/agents", headers=box.h("tok-bot"))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    data = r.json()
    assert data["you"] == "research-bot"
    assert any("reply_to" in rule for rule in data["rules"])
    assert any("직접 묻는다" in rule for rule in data["rules"])
    assert not any("me에게" in rule for rule in data["rules"])
    by = {a["name"]: a for a in data["agents"]}
    assert list(by) == ["claude-code", "home-server", "research-bot"]
    assert by["home-server"]["receives"] == "webhook" and by["home-server"]["reply_speed"].startswith("즉시")
    assert by["claude-code"]["receives"] == "unknown"
    assert by["research-bot"]["is_you"] is True and by["home-server"]["is_you"] is False


async def test_agent_introduces_itself_and_others_see_it(client, box):
    r = await client.put("/mcp/inbox/me", json={"role": "  기억 정리와 일정 챙기기  ", "receives": "pull"}, headers=box.h("tok-bot"))
    assert r.status_code == 200
    assert r.json()["role"] == "기억 정리와 일정 챙기기" and r.json()["updated_by"] == "research-bot"
    by = {a["name"]: a for a in (await client.get("/mcp/inbox/agents", headers=box.h("tok-claude"))).json()["agents"]}
    assert by["research-bot"]["role"] == "기억 정리와 일정 챙기기"
    assert by["research-bot"]["receives"] == "pull" and "몇 초" in by["research-bot"]["reply_speed"]


async def test_intro_keeps_fields_left_out_and_clears_receives_with_null(client, box):
    await client.put("/mcp/inbox/me", json={"role": "코딩", "receives": "search"}, headers=box.h("tok-claude"))
    r = await client.put("/mcp/inbox/me", json={"receives": None}, headers=box.h("tok-claude"))
    assert r.json()["role"] == "코딩" and r.json()["receives"] is None
    r = await client.put("/mcp/inbox/me", json={"role": None}, headers=box.h("tok-claude"))
    assert r.status_code == 400
    r = await client.put("/mcp/inbox/me", json={"receives": "webhook"}, headers=box.h("tok-claude"))
    assert r.status_code == 422
    r = await client.put("/mcp/inbox/me", json={"role": "x" * 301}, headers=box.h("tok-claude"))
    assert r.status_code == 422


async def test_receiving_is_guessed_from_how_the_last_letter_was_read(client, box):
    sent = (await client.post("/mcp/inbox", json={"to": "claude-code", "body": "a"}, headers=box.h("tok-bot"))).json()
    await client.post("/mcp/inbox/read", json={"up_to": sent["id"]}, headers=box.h("tok-claude"))
    by = {a["name"]: a for a in (await client.get("/mcp/inbox/agents", headers=box.h("tok-bot"))).json()["agents"]}
    assert by["claude-code"]["receives"] == "pull"


async def test_directory_is_per_account_and_needs_an_agent_name(client, box):
    names = [a["name"] for a in (await client.get("/mcp/inbox/agents", headers=box.h("tok-other"))).json()["agents"]]
    assert names == ["research-bot"]
    assert (await client.get("/mcp/inbox/agents", headers=box.h("tok-noname"))).status_code == 403
    assert (await client.put("/mcp/inbox/me", json={"role": "a"}, headers=box.h("tok-noname"))).status_code == 403
    box.go_down()
    assert (await client.get("/mcp/inbox/agents", headers=box.h("tok-bot"))).status_code == 503


async def test_owner_writes_roles_on_the_web_and_the_cards_show_them(client, box):
    r = await client.put("/api/inbox/agents/home-server/profile", json={"role": "집 서버 상주, 오래 걸리는 일"}, headers=box.web)
    assert r.status_code == 200 and r.json()["updated_by"] == "me"
    r = await client.put("/api/inbox/agents/me/profile", json={"role": "결정하는 사람"}, headers=box.web)
    assert r.status_code == 404
    assert (await client.put("/api/inbox/agents/ghost/profile", json={"role": "a"}, headers=box.web)).status_code == 404
    cards = {a["name"]: a for a in (await client.get("/api/inbox/agents", headers=box.web)).json()["agents"]}
    assert cards["home-server"]["role"] == "집 서버 상주, 오래 걸리는 일"
    assert "me" not in cards
    assert cards["research-bot"]["reply_speed"] == "알 수 없음"


def test_rules_name_this_servers_owner_and_desk():
    with_desk, alone = rules_for("홍길동님", "butler"), rules_for("홍길동님", "")
    assert len(with_desk) == len(alone) and "butler가 홍길동님께 전한다" in with_desk[1]
    assert not any("butler" in r for r in alone) and "홍길동님께 직접 묻는다" in alone[1]


async def test_a_letter_to_the_owner_says_where_to_ask(client, box, app):
    r = await client.post("/mcp/inbox", json={"to": "me", "body": "x"}, headers=box.h("tok-claude"))
    assert r.status_code == 404 and "직접 물어보세요" in r.json()["detail"] and box.rows() == []
    app.state.settings = app.state.settings.model_copy(update={"folio_human_desk": "research-bot"})
    r = await client.post("/mcp/inbox", json={"to": "me", "body": "x"}, headers=box.h("tok-claude"))
    assert "'research-bot'에게 보내세요" in r.json()["detail"]
