"""설정한 에이전트 이름: 어디서 읽고, 어떻게 저장하고, 모든 요청에 실리는지."""

from __future__ import annotations

import inspect
import io
import json
import re
import subprocess
from pathlib import Path

import pytest
from fake_folio import KEY, ME, OPEN_KEY, FakeFolio

import folio_memory
from folio_memory import cli, hooks, inbox_watch, mcp_stdio, release, unstick
from folio_memory.client import FolioMemoryError, MemoryClient
from folio_memory.config import AGENT_NAME_RULE, load_config, memory_url_of, save_config
from folio_memory.inbox import InboxClient

FX = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def config_file(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("FOLIO_MEMORY_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # 훅이 진짜 지침 파일에 쓰지 않게
    monkeypatch.setattr(inbox_watch, "desktop_notice", lambda letters: None)
    names = ("URL", "API_KEY", "SERVER_URL", "AGENT", "PROFILE", "SKIP_DIRS", "UNSTICK", "INBOX_WATCH_SECONDS")
    for name in (*(f"FOLIO_MEMORY_{n}" for n in names), "CLAUDE_CONFIG_DIR", "KIMI_CODE_HOME", "CLAUDE_CODE_ENTRYPOINT"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path / "config.json"


@pytest.fixture
def folio():
    f = FakeFolio()
    yield f
    f.close()


def _stdin(monkeypatch, text: str) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


# ── 설정 ──
def test_argument_beats_env_beats_file(monkeypatch):
    def seen(argument=None):
        c = load_config(agent=argument)
        return c.agent, c.agent_source

    assert seen() == (None, None)
    save_config("http://h/memory", KEY, agent="laptop")
    assert seen() == ("laptop", "file")
    monkeypatch.setenv("FOLIO_MEMORY_AGENT", " home-server ")
    assert seen() == ("home-server", "env")
    assert seen("research-bot") == ("research-bot", "argument")
    monkeypatch.setenv("FOLIO_MEMORY_AGENT", "  ")
    assert seen() == ("laptop", "file")


def test_set_agent_changes_only_its_own_field(config_file):
    before = {"url": "http://h/memory", "api_key": KEY, "server_url": "http://h", "profile": "work", "timeout": 3}
    config_file.write_text(json.dumps(before))
    config_file.chmod(0o644)
    assert cli.main(["set-agent", "laptop"]) == 0
    assert json.loads(config_file.read_text()) == {**before, "agent": "laptop"}
    assert oct(config_file.stat().st_mode)[-3:] == "600"
    assert cli.main(["set-agent", "--clear"]) == 0
    assert json.loads(config_file.read_text()) == before
    assert oct(config_file.stat().st_mode)[-3:] == "600"


def test_login_saves_the_agent_and_keeps_what_it_was_not_given(folio, config_file, monkeypatch, capsys):
    monkeypatch.setattr(MemoryClient, "recall", lambda self, *a, **k: [])
    save_config("http://old/memory", "old-key", profile="work")
    _stdin(monkeypatch, OPEN_KEY + "\n")
    assert cli.main(["login", "--server", folio.url, "--agent", "laptop"]) == 0
    assert "정상 · 내 이름 laptop" in capsys.readouterr().out
    saved = {"url": folio.url + "/memory", "api_key": OPEN_KEY, "server_url": folio.url, "profile": "work", "agent": "laptop"}
    assert json.loads(config_file.read_text()) == saved
    assert oct(config_file.stat().st_mode)[-3:] == "600"
    _stdin(monkeypatch, OPEN_KEY + "\n")  # 토큰만 바꾸는 로그인이 이름을 지우면 편지와 브리프 칸이 끊긴다
    assert cli.main(["login", "--server", folio.url]) == 0
    assert json.loads(config_file.read_text()) == saved


def test_a_name_is_checked_here_before_the_server_hears_it(sent, monkeypatch):
    """server는 처음 듣는 이름을 주소록에 올린다. 저장하는 명령은 틀린 이름을 보내지 않고, set-agent는 맞는 이름도 보내지 않는다."""
    _stdin(monkeypatch, KEY + "\n")
    assert cli.main(["login", "--server", "http://h", "--agent", "Lap Top"]) != 0
    assert cli.main(["set-agent", "Lap Top"]) != 0
    assert cli.main(["set-agent", "laptop"]) == 0
    assert sent == []


def test_checking_a_name_puts_it_in_the_address_book_but_not_in_the_file(folio, config_file, capsys):
    save_config(memory_url_of(folio.url), OPEN_KEY, server_url=folio.url)
    before = config_file.read_bytes()
    assert cli.main(["status", "--agent", "Bad_Name"]) == 2  # server가 거절한 이름은 올라가지 않는다
    assert cli.main(["status", "--agent", "research-bot2"]) == 0
    names = [a["name"] for a in folio.agents]
    assert "research-bot2" in names and "Bad_Name" not in names and config_file.read_bytes() == before
    with pytest.raises(SystemExit):
        cli.main(["status", "--help"])
    assert "주소록에는 올라간다" in " ".join(capsys.readouterr().out.split())


def test_login_checks_with_the_new_name(folio, config_file, monkeypatch, capsys):
    """저장된 이름이 틀려 거절되던 사람이 login --agent로 고칠 수 있다."""
    monkeypatch.setattr(MemoryClient, "recall", lambda self, *a, **k: self.health())  # 가짜 서버에는 검색이 없다
    save_config(memory_url_of(folio.url), KEY, server_url=folio.url, agent="laptop")
    _stdin(monkeypatch, KEY + "\n")
    assert cli.main(["login", "--server", folio.url]) == 1
    assert "고정되어 있어 'laptop'" in capsys.readouterr().err
    _stdin(monkeypatch, KEY + "\n")
    assert cli.main(["login", "--server", folio.url, "--agent", ME]) == 0
    assert json.loads(config_file.read_text())["agent"] == ME


def test_set_agent_tells_when_the_environment_wins(monkeypatch, capsys):
    assert cli.main(["set-agent", "laptop"]) == 0
    assert "FOLIO_MEMORY_AGENT" not in capsys.readouterr().out
    monkeypatch.setenv("FOLIO_MEMORY_AGENT", "home-server")
    assert cli.main(["set-agent", "laptop"]) == 0
    out = capsys.readouterr().out
    assert "에이전트 home-server" in out and "참고: 환경 변수 FOLIO_MEMORY_AGENT가" in out


BROKEN = {
    "남은 쉼표": (b'{"url": "http://h/memory",\n "api_key": "secret-key",}', "2번째 줄"),
    "BOM": (b'\xef\xbb\xbf{"url": "http://h/memory", "api_key": "secret-key"}', "BOM"),
    "목록": (b'["secret-key"]', "{ }"),
}


@pytest.mark.parametrize("kind", BROKEN)
@pytest.mark.parametrize("argv", [["set-agent", "laptop"], ["set-agent", "--clear"], ["set-server", "URL"], ["login", "--server", "URL"]])
def test_a_file_that_cannot_be_read_is_never_overwritten(folio, config_file, monkeypatch, capsys, kind, argv):
    content, why = BROKEN[kind]
    config_file.write_bytes(content)
    monkeypatch.setenv("FOLIO_MEMORY_API_KEY", KEY)  # 키가 다른 데서 와도 파일은 지킨다
    monkeypatch.setattr(MemoryClient, "recall", lambda self, *a, **k: [])
    _stdin(monkeypatch, KEY + "\n")
    assert cli.main([folio.url if a == "URL" else a for a in argv]) != 0
    assert config_file.read_bytes() == content
    err = capsys.readouterr().err
    assert why in err and str(config_file) in err and "folio-memory login" in err and "secret-key" not in err


def test_status_tells_that_the_file_is_broken(config_file, sent, capsys):
    config_file.write_bytes(BROKEN["BOM"][0])
    assert cli.main(["status"]) == 2
    assert "BOM" in capsys.readouterr().err


@pytest.mark.parametrize("bad", ["me", "shared", "Laptop", "노트북", "my laptop", "a_b", "-x", "a" * 41, "", "a\nb"])
@pytest.mark.parametrize("command", ["set-agent", "login"])
def test_wrong_name_is_not_saved(config_file, monkeypatch, capsys, command, bad):
    save_config("http://h/memory", KEY, agent="laptop")
    before = config_file.read_text()
    monkeypatch.setattr(MemoryClient, "recall", lambda self, *a, **k: [])
    _stdin(monkeypatch, KEY + "\n")
    argv = ["set-agent", "--", bad] if command == "set-agent" else ["login", "--server", "http://h", f"--agent={bad}"]
    assert cli.main(argv) != 0
    assert config_file.read_text() == before
    assert capsys.readouterr().err.strip().splitlines() == [f"저장하지 않음: {AGENT_NAME_RULE}"]


# ── 모든 요청에 실리는가 ──
ANSWER = {
    **{k: [] for k in ("results", "pages", "cards", "messages", "agents", "history", "usage", "scopes", "rules")},
    **{"inserted": 0, "duplicates": 0, "profile": "personal", "status": "applied", "created": True, "id": 1, "marked": 0},
    **{"ok": True, "chunks": 0, "shared": "공용", "agent": None, "agent_body": "", "you": "laptop", "to_agent": "x"},
    "page": {"id": 1, "title": "제목", "version": 1, "current": "글"},
}


@pytest.fixture
def sent(monkeypatch):
    """요청이 나가는 한 곳을 막고, 나가려던 요청을 모두 적는다."""
    box: list[dict] = []

    def urlopen(req, timeout):
        box.append(
            {
                "path": req.full_url.removeprefix("http://h"),
                "agent": req.get_header("X-agent-id"),
                "tool": req.get_header("X-agent-tool"),
                "body": json.loads(req.data) if req.data else None,
            }
        )
        return io.BytesIO(json.dumps(ANSWER).encode())

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr(release, "spawn_apply", lambda target: None)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, "", ""))
    return box


SAMPLES = {"str": "x", "int": 1, "bool": True, "dict": {}, "list[str]": ["x"], "list[dict]": [{"uuid": "u", "role": "user", "text": "x"}]}
NEEDED = {"introduce": {"role": "코딩"}}  # 선택 인자라도 하나는 있어야 하는 것


def _call_every_method(client) -> None:
    """공개 메서드를 모두 부른다. 메서드를 더하면 저절로 들어온다."""
    for name, fn in inspect.getmembers(client, inspect.ismethod):
        if name.startswith("_"):
            continue
        required = [p for p in inspect.signature(fn).parameters.values() if p.default is p.empty]
        fn(**{p.name: SAMPLES[str(p.annotation)] for p in required}, **NEEDED.get(name, {}))


def _hook(event: str, agent: str, monkeypatch) -> None:
    transcript = str(FX / f"{agent.removesuffix('-code')}.jsonl")
    asked = "예전에 정한 배포 방법이 있나요?"
    if agent == "antigravity":
        payload = {"conversationId": event, "lastUserInput": asked, "transcriptPath": transcript}
    else:
        payload = {"session_id": event, "prompt": asked, "transcript_path": transcript, "last_assistant_message": "비밀번호를 알려 주세요."}
        payload["hook_event_name"] = "SessionEnd"  # 새 줄이 없어도 서버에 알린다
    _stdin(monkeypatch, json.dumps(payload))
    hooks.main([event, "--agent", agent])


CLI_CALLS = [
    ["login", "--server", "http://h"],
    ["set-server", "http://h"],
    ["status"],
    ["remember", "사실"],
    ["add", "사실"],
    ["search", "질문"],
    ["recall", "질문"],
    ["brief"],
    ["brief", "all"],
    ["brief", "set", "laptop"],
    ["profile", "sync"],
    ["pages"],
    ["page", "work", "shop"],
    ["history", "work", "shop"],
    ["cards"],
    ["approve", "1"],
    ["reject", "1"],
    ["usage"],
    ["inbox", "list"],
    ["inbox", "agents"],
    ["inbox", "send", "x", "글"],
    ["inbox", "read", "1"],
    ["inbox", "me", "--role", "코딩"],
]
ELSEWHERE = {"mcp", "hook", "release-apply", "upload", "set-agent"}  # 아래에서 따로 부른다. set-agent는 요청을 내지 않는다


def _run_everything(sent, monkeypatch) -> dict[str, list[dict]]:
    """길마다 나간 요청. 길 하나가 아무 요청도 내지 않으면 시험이 비어 있는 것이라 실패한다."""
    out: dict[str, list[dict]] = {}

    def path(name, fn, *args):
        start = len(sent)
        fn(*args)
        out[name] = sent[start:]
        assert out[name], f"{name}: 요청이 나가지 않았다"

    path("MemoryClient", _call_every_method, MemoryClient())
    path("InboxClient", _call_every_method, InboxClient())
    for agent in hooks.AGENTS:
        path(f"hook session-start {agent}", _hook, "session-start", agent, monkeypatch)
        if agent != "kimi":
            path(f"hook user-prompt {agent}", _hook, "user-prompt", agent, monkeypatch)
            path(f"hook stop {agent}", _hook, "stop", agent, monkeypatch)
    for agent in hooks.UNSTICK_AGENTS:
        path(f"hook unstick {agent}", _hook, "unstick", agent, monkeypatch)

    # 편지 감시: 한 번 보고, 판을 맞추고, 끝낸다
    ticks = iter([0, 0, 0, 1, 1, 1, 99_999, 99_999, 99_999, 99_999])
    monkeypatch.setattr(inbox_watch, "RELEASE_EVERY", 0)
    watch = inbox_watch.watch
    monkeypatch.setattr(inbox_watch, "watch", lambda *a, **k: watch(*a, **k, sleep=lambda s: None, clock=lambda: next(ticks)))
    path("hook inbox-watch claude-code", _hook, "inbox-watch", "claude-code", monkeypatch)
    path("release-apply", cli.main, ["release-apply", "9.9.9"])

    calls = [{"name": "memory_search", "arguments": {"query": "x"}}, {"name": "inbox_agents", "arguments": {}}, {"name": "inbox_read"}]
    lines = [json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": p}) for i, p in enumerate(calls)]
    path("mcp", lambda: mcp_stdio.serve(io.StringIO("\n".join(lines)), io.StringIO()))
    assert len(out["mcp"]) == 3

    path("cli upload", cli.main, ["upload", str(FX / "claude.jsonl")])
    for argv in CLI_CALLS:
        _stdin(monkeypatch, KEY + "\n")
        path("cli " + " ".join(argv[:2]), cli.main, argv)
    return out


@pytest.mark.parametrize("name", ["laptop", None])
def test_no_request_leaves_without_the_configured_name(sent, monkeypatch, name):
    save_config("http://h/memory", KEY, server_url="http://h", agent=name)
    paths = _run_everything(sent, monkeypatch)
    assert {r["agent"] for r in sent} == {name}
    for path, requests in paths.items():
        kind, *rest = path.split()
        tool = rest[-1] if kind == "hook" else {"cli": "cli", "mcp": "mcp", "release-apply": "claude-code"}.get(kind)
        assert {r["tool"] for r in requests} == {tool}, path  # 이름이 없어도 도구는 싣는다


def test_every_command_is_covered():
    """명령을 더하면 위 시험에도 더하게 한다."""
    actions = [a for a in cli.build_parser()._actions if a.dest == "cmd"]
    assert set(actions[0].choices or ()) == {c[0] for c in CLI_CALLS} | ELSEWHERE


def test_only_transport_talks_to_the_network():
    """다른 파일이 스스로 요청을 보내면 이름이 빠진다."""
    src = Path(folio_memory.__file__).parent
    network = re.compile(r"\burlopen\b|urllib\.request|^\s*(import|from) (http|socket|asyncio|ssl)\b", re.M)
    assert [f.name for f in sorted(src.glob("*.py")) if network.search(f.read_text("utf-8"))] == ["transport.py"]


def test_body_still_carries_the_tool_name(sent, monkeypatch):
    save_config("http://h/memory", KEY, agent="laptop")
    _hook("user-prompt", "codex", monkeypatch)
    _hook("stop", "claude-code", monkeypatch)
    cli.main(["remember", "사실"])
    cli.main(["search", "질문"])
    cli.main(["upload", str(FX / "codex.jsonl")])
    unstick.decide(MemoryClient(), "codex", {"session_id": "s", "last_assistant_message": "비밀번호를 알려 주세요."}, None)
    bodies = [(r["path"].rsplit("/", 1)[-1], r["body"]["agent"]) for r in sent]
    assert bodies == [
        ("recall", "codex"),
        ("lines", "claude-code"),
        ("episodes", "cli"),
        ("recall", "cli"),
        ("lines", "codex"),
        ("recall", "codex"),
    ]


def test_name_that_cannot_be_a_header_is_explained(sent, monkeypatch):
    monkeypatch.setenv("FOLIO_MEMORY_AGENT", "노트북")
    with pytest.raises(FolioMemoryError, match="영어 소문자"):
        MemoryClient().health()
    assert sent == []


# ── 서버의 규칙 (가짜 서버) ──
def _box(folio, key: str, agent: str | None = None) -> InboxClient:
    save_config(memory_url_of(folio.url), key, server_url=folio.url)
    return InboxClient(load_config(agent=agent))


def test_open_token_is_whoever_the_request_says(folio):
    folio.deliver("research-bot", "노트북에게", to="laptop")
    folio.deliver("research-bot", "다른 이에게")
    laptop, server = _box(folio, OPEN_KEY, "laptop"), _box(folio, OPEN_KEY, "home-server")
    assert [m["body"] for m in laptop.unread().messages] == ["노트북에게"]
    assert laptop.mark_read(99) == 1 and laptop.unread().messages == []
    assert server.agents()["you"] == "home-server"
    assert laptop.send("home-server", "부탁")["from_agent"] == "laptop"
    assert [a["name"] for a in laptop.agents()["agents"] if a["is_you"]] == ["laptop"]


def test_refusals_reach_the_user_word_for_word(folio, capsys):
    for key, name, status, words in (
        (OPEN_KEY, None, 403, "에이전트 이름을 정해 주세요. 우편함은 이름을 밝힌 요청만"),
        (KEY, "laptop", 403, f"에이전트 '{ME}'로 고정되어 있어 'laptop'(으)로 쓸 수 없습니다"),
        (OPEN_KEY, "Laptop", 422, "영어 소문자·숫자·하이픈"),
    ):
        with pytest.raises(FolioMemoryError) as e:
            _box(folio, key, name).unread()
        assert e.value.status == status and words in e.value.message
    _box(folio, OPEN_KEY)
    assert cli.main(["inbox", "list"]) == 2
    assert "설정의 agent(set-agent <이름>)에" in capsys.readouterr().err
    assert _box(folio, KEY, ME).agents()["you"] == ME


def test_a_letter_that_cannot_be_sent_says_why(folio):
    """꺼 둔 에이전트는 다시 켤 수 있으니, 없는 에이전트와 다르게 말한다."""
    folio.retired.add("home-server")
    box = _box(folio, KEY)
    for to, why in (("home-server", "'home-server'은(는) 꺼 둔 에이전트입니다"), ("lapotp", "'lapotp' 에이전트가 없습니다")):
        with pytest.raises(FolioMemoryError) as e:
            box.send(to, "부탁")
        assert e.value.status == 404 and why in e.value.message
        assert e.value.message.endswith("보낼 수 있는 곳: claude-code, research-bot")


def test_a_token_pinned_to_me_has_no_inbox(folio):
    folio.tokens["web"] = "me"
    with pytest.raises(FolioMemoryError) as e:
        _box(folio, "web").agents()
    assert e.value.status == 403
    assert "me" not in [a["name"] for a in _box(folio, KEY).agents()["agents"]]


# ── 떠 있는 채로 이름을 바꾸면 ──
def _tool_call(name: str, **arguments) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})


def test_open_bridge_follows_the_name(sent, config_file):
    save_config("http://h/memory", KEY, server_url="http://h", agent="laptop")

    def session():
        yield _tool_call("memory_search", query="x")
        yield _tool_call("inbox_agents")
        cli.main(["set-agent", "home-server"])
        yield _tool_call("memory_search", query="x")
        yield _tool_call("inbox_agents")
        config_file.write_text("")  # 다른 프로그램이 파일을 쓰는 중이면 쓰던 이름으로 보낸다
        yield _tool_call("inbox_agents")

    mcp_stdio.serve(session(), io.StringIO())
    assert [(r["agent"], r["tool"]) for r in sent] == [("laptop", "mcp")] * 2 + [("home-server", "mcp")] * 3


def test_letters_opened_under_the_old_name_cannot_be_answered_under_the_new(folio):
    first = folio.deliver("research-bot", "노트북에게", to="laptop")
    other = folio.deliver("research-bot", "서버에게", to="home-server")
    second = folio.deliver("research-bot", "노트북에게 또", to="laptop")
    _box(folio, OPEN_KEY)
    cli.main(["set-agent", "laptop"])

    def session():
        yield _tool_call("inbox_read")
        cli.main(["set-agent", "home-server"])
        yield _tool_call("inbox_done", up_to=second["id"])

    out = io.StringIO()
    mcp_stdio.serve(session(), out)
    assert json.loads(out.getvalue().splitlines()[-1])["result"]["isError"] is True
    assert [m["read_at"] for m in (first, other, second)] == [None] * 3  # 열지 않은 편지가 읽음이 되면 아무도 보지 못한다


WATCH = inbox_watch.WatchSettings(interval=30, lifetime=90, desktop=False, skip_dirs=())


def _watch(box: InboxClient, session: str, during=lambda: None, **kw) -> tuple[int, str]:
    now = [0.0]

    def sleep(seconds: float) -> None:
        now[0] += seconds
        during()

    return inbox_watch.watch(box, {"session_id": session}, settings=WATCH, sleep=sleep, clock=lambda: now[0], parent_pid=lambda: 1, **kw)


def test_running_watch_follows_the_name(folio, monkeypatch):
    _box(folio, OPEN_KEY)
    cli.main(["set-agent", "laptop"])
    folio.deliver("research-bot", "서버에게", to="home-server")
    real = inbox_watch.watch
    clock = [0.0]

    def sleep(seconds: float) -> None:
        clock[0] += seconds
        cli.main(["set-agent", "home-server"])

    monkeypatch.setattr(
        inbox_watch, "watch", lambda *a, **k: real(*a, **k, settings=WATCH, sleep=sleep, clock=lambda: clock[0], parent_pid=lambda: 1)
    )
    code, message = inbox_watch.run_hook("claude-code", json.dumps({"session_id": "s"}))
    assert code == 2 and "새 편지 1통" in message and clock[0] == 30


def test_watches_of_two_names_do_not_stop_each_other(folio):
    laptop, server = _box(folio, OPEN_KEY, "laptop"), _box(folio, OPEN_KEY, "home-server")

    def meanwhile() -> None:  # laptop이 지켜보는 사이 home-server 세션이 답을 마치고, 그 뒤 laptop에 편지가 온다
        if not folio.letters:
            assert _watch(server, "b") == (0, "")
            folio.deliver("research-bot", "노트북에게", to="laptop")

    assert _watch(laptop, "a", meanwhile)[0] == 2


def test_a_later_letter_to_one_name_does_not_hide_an_earlier_one_to_another(folio):
    folio.deliver("research-bot", "노트북에게", to="laptop")
    folio.deliver("research-bot", "서버에게", to="home-server")
    laptop, server = _box(folio, OPEN_KEY, "laptop"), _box(folio, OPEN_KEY, "home-server")
    assert _watch(server, "b")[0] == 2
    assert _watch(laptop, "a")[0] == 2
    assert _watch(laptop, "a") == (0, "")  # 같은 이름으로는 한 번만


def test_install_without_a_name_keeps_its_records(folio, tmp_path):
    records = tmp_path / "state" / "inbox"
    records.mkdir(parents=True)
    (records / "announced").write_text("1")
    folio.deliver()
    box = _box(folio, KEY)
    assert _watch(box, "a") == (0, "")  # 업데이트 전에 알린 편지는 다시 알리지 않는다
    folio.deliver()
    assert _watch(box, "a")[0] == 2 and (records / "announced").read_text() == "2"


def test_status_shows_the_name_and_where_it_came_from(folio, monkeypatch, capsys):
    def status(*argv) -> tuple[int, str]:
        code = cli.main(["status", *argv])
        return code, capsys.readouterr().out

    _box(folio, KEY)
    code, out = status()
    assert code == 0 and "에이전트 없음" in out and f"내 이름 {ME}" in out
    _box(folio, OPEN_KEY)
    cli.main(["set-agent", "laptop"])
    capsys.readouterr()
    code, out = status()
    assert code == 0 and "에이전트 laptop (설정 파일)" in out and "내 이름 laptop" in out
    monkeypatch.setenv("FOLIO_MEMORY_AGENT", "home-server")
    code, out = status()
    assert "에이전트 home-server (환경 변수" in out and "내 이름 home-server" in out
    code, out = status("--agent", "research-bot")
    assert "에이전트 research-bot (인자)" in out and "내 이름 research-bot" in out
    folio.retired.add("home-server")
    code, out = status()
    assert code == 2 and "에이전트 home-server" in out and "꺼 둔 에이전트입니다" in out
    monkeypatch.setenv("FOLIO_MEMORY_AGENT", "Bad_Name")
    code, out = status()
    assert code == 2 and "에이전트 Bad_Name" in out and "영어 소문자·숫자·하이픈" in out


def test_status_json_keeps_its_fields(folio, capsys):
    _box(folio, OPEN_KEY)
    assert cli.main(["--json", "status"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["agent"] is None and out["agent_source"] is None and "set-agent <이름>" in out["inbox"]


def test_watch_stops_on_a_wrong_name(folio):
    settings = inbox_watch.WatchSettings(interval=1, lifetime=60, desktop=False, skip_dirs=())
    slept: list[float] = []
    box = _box(folio, OPEN_KEY, "Bad_Name")
    assert inbox_watch.watch(box, {"session_id": "s"}, settings=settings, sleep=slept.append) == (0, "")
    assert slept == []
