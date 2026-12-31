"""우편함: 설정(server_url), 클라이언트, MCP 도구, 질문 때 알림, 지켜보기(asyncRewake)."""

from __future__ import annotations

import io
import json

import pytest
from fake_folio import KEY, MEMORY_TOOLS, FakeFolio

from folio_memory import cli, hooks, inbox_watch, mcp_stdio
from folio_memory.client import MemoryClient
from folio_memory.config import MEMORY_MOUNT, Config, load_config, memory_url_of, save_config, update_config
from folio_memory.inbox import InboxClient, InboxError, InboxNotConfigured, InboxTools, Unread
from folio_memory.inbox_watch import WatchSettings


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("FOLIO_MEMORY_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # 세션 시작 훅이 진짜 ~/.claude/rules에 쓰지 않게
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    for name in ("FOLIO_MEMORY_URL", "FOLIO_MEMORY_API_KEY", "FOLIO_MEMORY_SERVER_URL", "FOLIO_MEMORY_AGENT", "CLAUDE_CODE_ENTRYPOINT"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def folio():
    f = FakeFolio()
    yield f
    f.close()


@pytest.fixture
def cfg(folio) -> Config:
    return Config(url=memory_url_of(folio.url), api_key=KEY, timeout=5, server_url=folio.url)


# ── 설정 ──
def test_login_server_sets_both_addresses(folio, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(KEY + "\n"))
    monkeypatch.setattr(MemoryClient, "recall", lambda self, *a, **k: [])
    assert cli.main(["login", "--server", folio.url + "/"]) == 0
    c = load_config()
    assert (c.server_url, c.url, c.api_key) == (folio.url, folio.url + MEMORY_MOUNT, KEY)
    out = capsys.readouterr().out
    assert KEY not in out and "정상 · 내 이름 claude-code" in out


def test_login_url_only_is_memory_direct(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(KEY + "\n"))
    monkeypatch.setattr(MemoryClient, "recall", lambda self, *a, **k: [])
    assert cli.main(["--url", "http://127.0.0.1:8890", "login"]) == 0
    c = load_config()
    assert (c.url, c.server_url, c.inbox_configured) == ("http://127.0.0.1:8890", None, False)


def test_config_without_inbox_keeps_memory_and_set_server_adds_it(folio, capsys):
    # 우편함 주소가 없는 설정: url·api_key만 있다. 기억은 되고, 우편함은 꺼져 있다 (url에서 짐작하지 않는다).
    save_config(folio.url + MEMORY_MOUNT, KEY)
    old = load_config()
    assert old.configured and not old.inbox_configured and old.server_url is None
    with pytest.raises(InboxNotConfigured):
        InboxClient(old).unread()
    assert cli.main(["set-server", folio.url]) == 0
    new = load_config()
    assert (new.server_url, new.url, new.api_key) == (folio.url, folio.url + MEMORY_MOUNT, KEY)
    assert "참고" not in capsys.readouterr().out  # memory 주소가 이미 그 server를 거친다


def test_set_server_refuses_unreachable_and_keeps_file(tmp_path, capsys):
    save_config("http://127.0.0.1:8890", KEY)
    before = (tmp_path / "config.json").read_text()
    assert cli.main(["set-server", "http://127.0.0.1:9"]) == 1
    assert (tmp_path / "config.json").read_text() == before


def test_server_url_env_and_update_keeps_key(tmp_path, monkeypatch):
    save_config("http://h/memory", KEY, server_url="http://h/")
    update_config(server_url="http://other")
    data = json.loads((tmp_path / "config.json").read_text())
    assert data == {"url": "http://h/memory", "api_key": KEY, "server_url": "http://other"}
    assert oct((tmp_path / "config.json").stat().st_mode)[-3:] == "600"
    monkeypatch.setenv("FOLIO_MEMORY_SERVER_URL", "http://env/")
    assert load_config().server_url == "http://env"


# ── 클라이언트 ──
def test_client_speaks_server_shapes(folio, cfg):
    box = InboxClient(cfg)
    folio.deliver("research-bot", "첫 편지")
    folio.deliver("home-server", "둘째")
    u = box.unread(limit=1)
    assert [m["body"] for m in u.messages] == ["첫 편지"] and u.has_more and u.count_label() == "1+"
    assert box.mark_read(1) == 1 and [m["id"] for m in box.unread().messages] == [2]
    assert box.send("research-bot", "부탁", {"reply_to": 2})["to_agent"] == "research-bot"
    assert folio.sent[-1] == {"to": "research-bot", "body": "부탁", "payload": {"reply_to": 2}}
    assert box.agents()["you"] == "claude-code"
    assert box.introduce(role="코딩 도우미", receives="pull")["receives"] == "pull"
    assert folio.calls[-1] == ("PUT", "/mcp/inbox/me")
    with pytest.raises(ValueError):
        box.introduce(receives="webhook")


def test_client_wrong_key_is_401(folio, cfg):
    from folio_memory import FolioMemoryError

    with pytest.raises(FolioMemoryError) as e:
        InboxClient(Config(cfg.url, "wrong", server_url=folio.url)).unread()
    assert e.value.status == 401


# ── MCP 도구 ──
def test_tools_read_reply_done(folio, cfg):
    tools = InboxTools(InboxClient(cfg))
    with pytest.raises(InboxError, match="연 편지가 아닙니다"):
        tools.done(1)
    first = folio.deliver("research-bot", "배포 확인 부탁")
    folio.deliver("home-server", "이건 답장", payload={"reply_to": 7})
    opened = json.loads(tools.read())
    assert (
        [x["id"] for x in opened["letters"]] == [1, 2] and "직접 쓴 말은 아닙니다" in opened["caution"] and "is_reply" in opened["caution"]
    )
    assert opened["letters"][1]["is_reply"] is True and "inbox_done(up_to=2)" in opened["next"]
    assert first["read_at"] is None  # 열기만 해서는 읽음이 아니다
    assert "답장을 보냈습니다" in tools.reply(1, "확인했어요")
    assert folio.sent[-1] == {"to": "research-bot", "body": "확인했어요", "payload": {"reply_to": 1}}
    with pytest.raises(InboxError, match="다시 답장하지 않습니다"):
        tools.reply(2, "또")
    assert "2통을 읽음" in tools.done(2)
    assert tools.read() == "안 읽은 편지가 없습니다."


def test_tools_send_checks_address_book(folio, cfg):
    tools = InboxTools(InboxClient(cfg))
    with pytest.raises(InboxError) as e:
        tools.send("nobody", "안녕")
    assert "research-bot: 비서" in str(e.value) and "claude-code" not in str(e.value)  # 자기 자신은 목록에 없다
    assert "받는 때: 몇 초 안에" in tools.send("research-bot", "안녕")


def test_tools_not_configured_tell_how_to_fix():
    tools = InboxTools(InboxClient(Config("http://x", "k")))
    with pytest.raises(InboxError, match="set-server"):
        tools.read()


def _bridge(folio, cfg, *msgs) -> list[dict]:
    out = io.StringIO()
    stdin = io.StringIO("".join(json.dumps(m) + "\n" for m in msgs))
    mcp_stdio.serve(stdin, out, MemoryClient(config=cfg), InboxClient(cfg))
    return [json.loads(ln) for ln in out.getvalue().splitlines()]


def test_mcp_bridge_adds_inbox_tools(folio, cfg):
    folio.deliver("research-bot", "편지 본문")
    got = _bridge(
        folio,
        cfg,
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "inbox_read", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "inbox_done", "arguments": {"up_to": "1"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "inbox_done", "arguments": {"up_to": 1}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "memory_search", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "inbox_agents"}},
    )
    names = [t["name"] for t in got[0]["result"]["tools"]]
    assert names == [MEMORY_TOOLS[0]["name"], "inbox_send", "inbox_read", "inbox_reply", "inbox_done", "inbox_agents"]
    assert "편지 본문" in got[1]["result"]["content"][0]["text"] and not got[1]["result"]["isError"]
    assert got[2]["result"]["isError"] and "positive integer" in got[2]["result"]["content"][0]["text"]
    assert "1통을 읽음" in got[3]["result"]["content"][0]["text"]
    assert got[4]["result"] == {"echo": "tools/call"}  # 기억 도구는 memory로 넘긴다
    assert json.loads(got[5]["result"]["content"][0]["text"])["you"] == "claude-code"


# ── 질문 때 알림 ──
class NoRecall(MemoryClient):
    def recall(self, *a, **k):  # 기억 검색은 이 시험의 관심이 아니다
        return []


def _run_prompt(cfg, sid="s1", agent="claude-code", **extra) -> dict:
    return hooks.run(
        "user-prompt", agent, json.dumps({"session_id": sid, "prompt": "지금 할 일 정리해 줄래요?", **extra}), NoRecall(config=cfg)
    )


def _status(cfg, sid="s1", **extra) -> str:
    """Claude Code: 사용자 화면 줄 (systemMessage)."""
    return _run_prompt(cfg, sid, **extra).get("systemMessage", "")


def _agy_notice(cfg, sid="s1") -> str:
    """Antigravity: 대화에 넣는 글."""
    payload = {"conversationId": sid, "lastUserInput": "지금 할 일 정리해 줄래요?"}
    steps = hooks.run("pre-invocation", "antigravity", json.dumps(payload), NoRecall(config=cfg)).get("injectSteps") or [{}]
    return steps[0].get("systemMessage", {}).get("systemMessage", "")


def test_prompt_status_shows_while_unread(folio, cfg):
    assert _run_prompt(cfg) == {}  # 편지 없음: 아무것도 안 냄
    folio.deliver()
    folio.deliver(sender="home-server")
    out = _run_prompt(cfg)
    assert "안 읽은 편지 2통" in out["systemMessage"] and "research-bot, home-server" in out["systemMessage"]
    assert "hookSpecificOutput" not in out  # 대화(모델)에는 넣지 않는다
    assert "2통" in _status(cfg)  # 남아 있는 동안 질문마다 보인다
    InboxClient(cfg).mark_read(1)
    assert "1통" in _status(cfg)
    InboxClient(cfg).mark_read(2)
    assert _status(cfg) == ""  # 다 읽으면 사라진다
    folio.deliver()
    assert _status(cfg, agent_id="sub") == ""  # 하위 에이전트에는 안 보임


def test_session_start_shows_status(folio, cfg):
    def start(agent="claude-code", **extra):
        return hooks.run("session-start", agent, json.dumps({"session_id": "s1", "source": "startup", **extra}), NoRecall(config=cfg))

    assert "systemMessage" not in start()
    folio.deliver()
    assert "안 읽은 편지 1통" in start()["systemMessage"]
    assert "systemMessage" not in start(agent_id="sub")  # 하위 에이전트에는 안 보임
    assert start(agent="antigravity") == {}  # Antigravity는 질문 때만 대화에 알린다


def test_prompt_status_over_limit(folio, cfg):
    for _ in range(51):
        folio.deliver()
    assert "50통 넘게" in _status(cfg)


def test_antigravity_notice_only_when_unread_grows(folio, cfg):
    assert _agy_notice(cfg) == ""
    folio.deliver()
    folio.deliver()
    assert "안 읽은 편지가 2통" in _agy_notice(cfg)
    assert _agy_notice(cfg) == ""  # 같은 수는 다시 안 알림
    InboxClient(cfg).mark_read(1)
    assert _agy_notice(cfg) == ""  # 줄어든 것은 안 알림
    folio.deliver()
    assert "2통" in _agy_notice(cfg)
    assert "2통" in _agy_notice(cfg, sid="other")  # 세션마다 한 번


def test_prompt_notice_survives_inbox_failure(folio, cfg):
    folio.fail_status = 503
    folio.deliver()
    assert _run_prompt(cfg) == {}
    assert _agy_notice(cfg) == ""


def test_notice_due_over_limit():
    many = Unread([{"id": i} for i in range(50)], has_more=True)
    assert inbox_watch.notice_due("3", many) and not inbox_watch.notice_due("50+", many)
    assert not inbox_watch.notice_due("", Unread([], False))


# ── 지켜보기 ──
class Clock:
    def __init__(self):
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.slept.append(s)
        self.now += s


SETTINGS = WatchSettings(interval=30, lifetime=300, desktop=True, skip_dirs=("~/auto",))


def _watch(cfg, clock, notified, hook_input=None, settings=SETTINGS, on_sleep=None):
    def sleep(s):
        clock.sleep(s)
        if on_sleep:
            on_sleep()

    return inbox_watch.watch(
        InboxClient(cfg),
        {"session_id": "s1", "cwd": "/tmp"} if hook_input is None else hook_input,
        settings=settings,
        sleep=sleep,
        clock=clock,
        notify=notified.append,
        parent_pid=lambda: 1,
    )


def test_watch_wakes_once_per_letter(folio, cfg):
    clock, notified = Clock(), []
    folio.deliver("research-bot")  # 지켜보기 전부터 있던 편지도 처음 보는 번호면 알린다
    code, msg = _watch(cfg, clock, notified)
    assert code == 2 and "새 편지 1통" in msg and "research-bot" in msg and "모두 1통" in msg and len(notified) == 1
    assert clock.slept == []
    # 깨어난 대화가 답을 마치면 다시 돈다: 같은 편지로는 또 깨우지 않고, 수명이 다하면 끝난다
    code, _ = _watch(cfg, clock, notified)
    assert code == 0 and sum(clock.slept) == 300
    # 다음 질문 때 대화에는 다시 넣지 않고, 사용자 화면 줄로만 남는다
    out = _run_prompt(cfg)
    assert "hookSpecificOutput" not in out and "1통" in out["systemMessage"]


def test_watch_sees_letter_arriving_later(folio, cfg):
    clock, notified = Clock(), []
    code, msg = _watch(cfg, clock, notified, on_sleep=lambda: clock.now >= 60 and not folio.letters and folio.deliver("home-server"))
    assert code == 2 and "home-server" in msg and clock.slept == [30, 30]


def test_watch_backs_off_then_gives_up_on_forbidden(folio, cfg):
    clock, notified = Clock(), []
    folio.fail_status = 503
    statuses = iter([503, 503, 403])

    def flip():
        folio.fail_status = next(statuses)

    assert _watch(cfg, clock, notified, on_sleep=flip) == (0, "")
    assert clock.slept == [60, 90, 120]  # 실패할수록 간격이 는다


def test_watch_newer_session_takes_over(folio, cfg):
    clock, notified = Clock(), []
    # 지켜보는 중에 다른 세션이 맡으면 앞의 것은 멈춘다
    code, _ = _watch(cfg, clock, notified, on_sleep=lambda: inbox_watch.claim_owner("other-session"))
    assert code == 0 and clock.slept == [30] and notified == []


@pytest.mark.parametrize(
    "hook_input,env",
    [
        ({"session_id": "s1", "agent_id": "sub"}, {}),
        ({"session_id": "s1"}, {"CLAUDE_CODE_ENTRYPOINT": "sdk-py"}),
        ({"session_id": "s1", "cwd": "~/auto/x"}, {}),
        ({}, {}),
    ],
)
def test_watch_skips_unwatched_sessions(folio, cfg, monkeypatch, hook_input, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    folio.deliver()
    clock, notified = Clock(), []
    assert _watch(cfg, clock, notified, hook_input) == (0, "") and folio.calls == []


def test_watch_settings_from_env(monkeypatch):
    monkeypatch.setenv("FOLIO_MEMORY_INBOX_WATCH_SECONDS", "5")
    monkeypatch.setenv("FOLIO_MEMORY_INBOX_WATCH_LIFETIME", "999999")
    monkeypatch.setenv("FOLIO_MEMORY_INBOX_DESKTOP_NOTICE", "false")
    monkeypatch.setenv("FOLIO_MEMORY_INBOX_WATCH_SKIP", "/a: /b")
    s = WatchSettings.from_env()
    assert (s.interval, s.lifetime, s.desktop) == (5, inbox_watch.MAX_LIFETIME_SECONDS, False)
    assert s.skip_dirs == ("/a", "/b")
    monkeypatch.delenv("FOLIO_MEMORY_INBOX_WATCH_SKIP")
    assert WatchSettings.from_env().skip_dirs == ()


def test_watch_hook_never_raises(monkeypatch):
    class Broken(InboxClient):
        def unread(self, *a, **k):
            raise RuntimeError("boom")

    b = Broken(Config("http://x", "k", server_url="http://x"))
    assert inbox_watch.run_hook("claude-code", json.dumps({"session_id": "s"}), b) == (0, "")
    assert inbox_watch.run_hook("claude-code", "not json", b) == (0, "")
