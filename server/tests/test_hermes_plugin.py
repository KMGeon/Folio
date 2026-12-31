"""The Hermes plugin (integrations/hermes): context in, turns out, and nothing on surfaces other people can read."""

import importlib.util
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parents[2] / "integrations" / "hermes"
HIT = {"id": "page:1", "text": "배포는 금요일에 하지 않는다", "score": 0.9, "source_type": "page", "page": "work/shop"}


class Ctx:
    """The part of Hermes' plugin context the plugin uses."""

    def __init__(self):
        self.env = {"FOLIO_BASE_URL": "https://folio.example.com/", "FOLIO_INBOX_TOKEN": "test-token"}
        self.settings, self.hooks, self.tools, self.sections = {}, {}, {}, {}
        self.surface, self.child, self.fork, self.origin = "tui", False, "", None

    def declared_secret(self, name):
        return self.env.get(name)

    def get_config(self, key, default=None):
        return self.settings.get(key, default)

    def secret_location(self):
        return "~/.hermes/.env"

    def session_cwd(self):
        return ""

    def session_surface(self):
        return self.surface

    def in_delegated_child(self):
        return self.child

    def fork_origin(self):
        return self.fork

    def turn_origin(self):
        return self.origin

    def register_hook(self, name, fn):
        self.hooks[name] = fn

    def register_tool(self, name, toolset, schema, handler, **kw):
        self.tools[name] = (toolset, schema, handler, kw)

    def register_system_prompt_section(self, id, content):
        self.sections[id] = content

    def on_unload(self, fn):
        self.unload = fn


class Folio:
    """Answers the SDK's calls and remembers them."""

    def __init__(self):
        self.calls, self.fail = [], False
        self.refuse, self.before_refusal = None, lambda: None  # an agent name the token may not use
        self.hits = [HIT]

    def __call__(self, client, method, path, body=None, query=None, timeout=None):
        if self.fail:
            raise RuntimeError("down")
        if self.refuse and client.config.agent == self.refuse:
            self.before_refusal()
            raise RuntimeError("HTTP 403")
        self.calls.append((path, body, client.config))
        if path.endswith("/brief"):
            return {"shared": "한국어로 답한다", "agent": "home-server", "agent_body": ""}
        if path.endswith("/recall"):
            return {"results": list(self.hits)}
        if path.endswith("/lines"):
            return {"inserted": len(body["lines"]), "duplicates": 0, "profile": "personal"}
        return {"result": {"content": [{"type": "text", "text": "찾은 기억"}]}}

    def uploads(self):
        return [body for path, body, _ in self.calls if path.endswith("/lines")]


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("FOLIO_MEMORY_SKIP_DIRS", raising=False)
    # Hermes loads the folder as a package of its own name
    spec = importlib.util.spec_from_file_location("hermes_folio_plugin", _ROOT / "__init__.py", submodule_search_locations=[str(_ROOT)])
    package = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "hermes_folio_plugin", package)
    spec.loader.exec_module(package)
    ctx, folio = Ctx(), Folio()
    package.register(ctx)
    client = sys.modules["hermes_folio_plugin.lib.folio_memory.client"].MemoryClient
    folio.real_request = client.request
    monkeypatch.setattr(client, "request", lambda self, *a, **kw: folio(self, *a, **kw))
    yield ctx, folio
    ctx.unload()
    for name in [n for n in sys.modules if n.startswith("hermes_folio_plugin.")]:
        del sys.modules[name]


def _recall(ctx, **kw):
    return ctx.hooks["pre_llm_call"](**{"user_message": "배포는 언제 하기로 했지?", "session_id": "s1", "platform": "tui", **kw})


def _say(ctx, turn="t1", **kw):
    said = {"user_message": "배포는 언제?", "assistant_response": "월요일입니다", "session_id": "s1", "turn_id": turn, "platform": "tui"}
    ctx.hooks["post_llm_call"](**{**said, **kw})
    ctx.unload()


def test_question_gets_memory_once_per_session(env):
    ctx, folio = env
    assert HIT["text"] in _recall(ctx)["context"]
    assert _recall(ctx) is None  # Hermes replays the first injection with the history
    config = folio.calls[0][2]
    assert (config.url, config.api_key) == ("https://folio.example.com/memory", "test-token")


def test_updated_page_is_reinjected_in_open_session(env):
    ctx, folio = env
    assert HIT["text"] in _recall(ctx)["context"]
    assert _recall(ctx) is None
    folio.hits = [{**HIT, "text": "배포는 화요일 오전에 한다", "date": "2026-12-21T00:00:00+00:00"}]
    assert "화요일 오전" in _recall(ctx)["context"]
    assert _recall(ctx) is None


@pytest.mark.parametrize("name", ["research-bot", None])
def test_every_request_says_which_agent_it_is(env, monkeypatch, name):
    ctx, folio = env
    if name:
        ctx.env["FOLIO_AGENT"] = f" {name} "
    sent = []
    client = sys.modules["hermes_folio_plugin.lib.folio_memory.client"].MemoryClient

    def urlopen(req, timeout):
        sent.append((req.get_header("X-agent-id"), req.get_header("X-agent-tool")))
        raise OSError("down")

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr(client, "request", folio.real_request)
    ctx.sections["folio-memory.brief"]({"platform": "tui"})
    _recall(ctx)
    ctx.tools["folio_search"][2]({"query": "배포"})
    _say(ctx)
    assert len(sent) >= 4 and set(sent) == {(name, "hermes")}


def test_agent_name_setting_is_declared():
    """Hermes hands a plugin only the settings its manifest names."""
    assert "- name: FOLIO_AGENT\n" in (_ROOT / "plugin.yaml").read_text()


def test_turn_is_uploaded_redacted_with_stable_ids(env):
    ctx, folio = env
    _say(ctx, user_message=[{"type": "text", "text": "password=hunter2hunter2"}, {"type": "image_url"}])
    (body,) = folio.uploads()
    assert [(x["uuid"], x["role"]) for x in body["lines"]] == [("hermes:s1:t1:user", "user"), ("hermes:s1:t1:assistant", "assistant")]
    assert "hunter2" not in body["lines"][0]["text"]
    assert body["agent"] == "hermes"


def test_turn_started_by_a_notification_uploads_only_the_answer(env):
    ctx, folio = env
    ctx.origin = "delegation_result"
    _say(ctx)
    assert [x["role"] for x in folio.uploads()[0]["lines"]] == ["assistant"]


def test_scheduled_report_in_the_chat_is_not_the_users_words(env):
    ctx, folio = env
    report = {"role": "user", "content": "보고", "display_kind": "internal_notification"}
    answer = {"role": "assistant", "content": "월요일입니다"}
    _say(ctx, "t1", conversation_history=[report, answer])
    _say(ctx, "t2", conversation_history=[report, answer, {"role": "user", "content": "배포는 언제?"}, answer])
    assert [[x["role"] for x in b["lines"]] for b in folio.uploads()] == [["assistant"], ["user", "assistant"]]


def test_kanban_instruction_is_not_the_users_words(env, monkeypatch):
    ctx, folio = env
    monkeypatch.setenv("HERMES_KANBAN_TASK", "t_1")
    _say(ctx, "t1", user_message="work kanban task t_1", platform="cli")  # 작업 번호를 묻는 길이 없는 옛 Hermes
    monkeypatch.delenv("HERMES_KANBAN_TASK")
    ctx.sessions = SimpleNamespace(kanban_task=lambda: "t_2")  # 플러그인을 따로 띄우면 환경 변수가 오지 않는다
    _say(ctx, "t2", user_message="work kanban task t_2", platform="cli")
    ctx.sessions = SimpleNamespace(kanban_task=lambda: None)
    _say(ctx, "t3", platform="cli")
    assert [[x["role"] for x in b["lines"]] for b in folio.uploads()] == [["assistant"], ["assistant"], ["user", "assistant"]]


def test_failed_turn_is_sent_with_the_next_one(env):
    ctx, folio = env
    folio.fail = True
    _say(ctx, "t1")
    folio.fail = False
    _say(ctx, "t2")
    assert [b["lines"][0]["uuid"] for b in folio.uploads()] == ["hermes:s1:t1:user", "hermes:s1:t2:user"]


def test_turns_refused_for_a_wrong_name_go_up_once_the_name_is_fixed(env):
    ctx, folio = env
    ctx.env["FOLIO_AGENT"] = "laptop"
    folio.refuse = "laptop"
    _say(ctx, "t1")
    _say(ctx, "t2")
    assert folio.uploads() == []
    ctx.env["FOLIO_AGENT"] = "research-bot"
    for turn in ("t3", "t4"):
        _say(ctx, turn)
    assert [b["lines"][0]["uuid"] for b in folio.uploads()] == [f"hermes:s1:t{n}:user" for n in (1, 2, 3, 4)]


def test_name_fixed_while_a_turn_is_being_refused(env):
    """The worker is still busy with the old name when the fixed turn arrives; nothing else would wake it."""
    ctx, folio = env
    ctx.env["FOLIO_AGENT"] = "laptop"
    asked, answer = threading.Event(), threading.Event()

    def refuse():
        asked.set()
        assert answer.wait(5)

    folio.refuse, folio.before_refusal = "laptop", refuse
    said = {"user_message": "배포는 언제?", "assistant_response": "월요일", "session_id": "s1", "platform": "tui"}
    ctx.hooks["post_llm_call"](**said, turn_id="t1")
    assert asked.wait(5)
    ctx.env["FOLIO_AGENT"] = "research-bot"
    ctx.hooks["post_llm_call"](**said, turn_id="t2")
    answer.set()
    deadline = time.monotonic() + 5
    while len(folio.uploads()) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert len(folio.uploads()) == 2


def test_session_end_flushes_only_sessions_it_uploaded(env):
    ctx, folio = env
    ctx.hooks["on_session_finalize"](session_id="other")
    _say(ctx)
    ctx.hooks["on_session_finalize"](session_id="s1")
    ctx.unload()
    assert [b.get("flush") for b in folio.uploads()] == [None, True]


@pytest.mark.parametrize("platform", ["telegram", "cron", "webhook", "subagent", ""])
def test_other_surfaces_neither_read_nor_write(env, platform):
    ctx, folio = env
    assert _recall(ctx, platform=platform) is None
    _say(ctx, platform=platform)
    assert ctx.sections["folio-memory.brief"]({"platform": platform or "telegram"}) == ""
    ctx.surface = "telegram"
    assert "error" in json.loads(ctx.tools["folio_search"][2]({"query": "배포"}))
    assert folio.calls == []


def test_setting_adds_a_surface(env):
    ctx, folio = env
    ctx.settings["platforms"] = "discord, telegram"
    assert _recall(ctx, platform="telegram")
    _say(ctx, platform="telegram")
    assert len(folio.uploads()) == 1


def test_children_and_side_questions_are_not_uploaded(env):
    ctx, folio = env
    _say(ctx, side_question_token="x")
    ctx.child = True
    _say(ctx)
    ctx.child, ctx.fork = False, "background_review"
    _say(ctx)
    assert folio.calls == []


def test_brief_and_tools(env):
    ctx, folio = env
    brief = ctx.sections["folio-memory.brief"]({"platform": "tui"})
    sdk = sys.modules["hermes_folio_plugin.lib.folio_memory.brief_file"]
    assert brief.startswith(f"<folio-memory-brief>\n# 공용\n{sdk.NOTICE}\n\n한국어로 답한다\n")  # precedence comes first
    assert brief.count(sdk.NOTICE) == 1 and "공용 칸은 드림이 대화를 보고 자동으로 고친다" in brief
    toolset, _, call, kw = ctx.tools["folio_search"]
    assert (toolset, kw["check_fn"]()) == ("folio", True)
    assert {"cli", "tui", "desktop", "local"} <= set(kw["default_platforms"])  # apps that talk through the gateway are "local"
    assert "telegram" not in kw["default_platforms"]
    assert call({"query": "배포"}) == "찾은 기억"
    assert folio.calls[-1][1]["params"] == {"name": "memory_search", "arguments": {"query": "배포"}}


def test_without_settings_or_server_the_chat_goes_on(env):
    ctx, folio = env
    folio.fail = True
    assert _recall(ctx) is None
    assert ctx.sections["folio-memory.brief"]({"platform": "tui"}) == ""
    assert "error" in json.loads(ctx.tools["folio_search"][2]({"query": "배포"}))
    folio.fail = False
    ctx.env.clear()
    assert _recall(ctx) is None
    _say(ctx)
    assert ctx.tools["folio_search"][3]["check_fn"]() is False
    assert folio.calls == []
