"""CLI · 플러그인 3종(Claude Code·Codex·Antigravity) · stdio MCP 를 실제 서버에 붙여 확인."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import fake_secrets
import pytest
from fake_folio import KEY, FakeFolio

from folio_memory.inbox_watch import MAX_LIFETIME_SECONDS
from folio_memory.mcp_stdio import INBOX_TOOLS

ROOT = Path(__file__).resolve().parents[2]
FX = ROOT / "sdk" / "tests" / "fixtures"
PLUGINS = ROOT.parent / "integrations"


def cli(env, *args, stdin=None):
    r = subprocess.run(
        [sys.executable, "-m", "folio_memory", "--json", *args], capture_output=True, text=True, env=env, input=stdin, timeout=60
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout) if r.stdout.strip() else None


def test_cli_end_to_end(cli_env, stack, tmp_path):
    assert cli(cli_env, "status")["ok"] is True
    r = cli(cli_env, "remember", "[work/cli-check] CLI 로 저장한 사실: 백업은 새벽 4시", "--repo", "cli-repo")
    assert (
        r["created"]
        and cli(cli_env, "remember", "[work/cli-check] CLI 로 저장한 사실: 백업은 새벽 4시", "--repo", "cli-repo")["created"] is False
    )
    hits = cli(cli_env, "search", "백업 몇 시", "--repo", "cli-repo")
    assert any("새벽 4시" in h["text"] for h in hits)
    up = cli(cli_env, "upload", str(FX / "antigravity.jsonl"), "--session", "cli-agy", "--repo", "cli-repo")
    assert (up["format"], up["lines"], up["inserted"]) == ("antigravity", 2, 2)
    stack.wait_jobs()
    pages = cli(cli_env, "pages")
    assert any(p["slug"] == "cli-check" for p in pages)
    page = cli(cli_env, "page", "work", "cli-check")
    assert "새벽 4시" in page["page"]["current"]
    assert cli(cli_env, "history", "work", "cli-check")["history"][0]["version"] >= 1
    assert "shared" in cli(cli_env, "brief")
    assert any(u["purpose"] == "embed" for u in cli(cli_env, "usage")["usage"])


def test_cli_login_never_echoes_key(stack, tmp_path):
    env = {"PATH": "/usr/bin:/bin", "FOLIO_MEMORY_CONFIG": str(tmp_path / "c.json"), "HOME": str(tmp_path)}
    # memory에 바로 붙기(--url): server가 없으니 우편함 주소는 저장하지 않는다
    r = subprocess.run(
        [sys.executable, "-m", "folio_memory", "--url", stack.url, "login"],
        input=stack.admin_key + "\n",
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    assert stack.admin_key not in r.stdout + r.stderr
    saved = json.loads((tmp_path / "c.json").read_text())
    assert saved["url"] == stack.url and "server_url" not in saved
    assert saved["api_key"] == stack.admin_key and oct((tmp_path / "c.json").stat().st_mode)[-3:] == "600"
    bad = subprocess.run(
        [sys.executable, "-m", "folio_memory", "--url", stack.url, "login"],
        input="wrong-key\n",
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert bad.returncode == 1


def test_plugins_in_sync():
    r = subprocess.run([sys.executable, str(PLUGINS / "sync.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def _hook(plugin: str, agent: str, event: str, payload: dict, env) -> dict:
    r = subprocess.run(
        ["python3", str(PLUGINS / plugin / "bin" / "folio-memory"), "hook", event, "--agent", agent],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout) if r.stdout.strip() else {}


# 세션 시작 때 대화가 아니라 파일로 브리프를 읽는 에이전트와 그 자리 (HOME 아래)
BRIEF_FILES = {
    "claude-code": ".claude/rules/folio-profile.md",
    "antigravity": ".gemini/config/rules/folio-profile.md",
}
CASES = [
    ("claude-code", "claude-code", "claude.jsonl", "UserPromptSubmit", "user-prompt"),
    ("codex", "codex", "codex.jsonl", "UserPromptSubmit", "user-prompt"),
    ("antigravity", "antigravity", "antigravity.jsonl", None, "pre-invocation"),
]


@pytest.mark.parametrize("plugin,agent,fixture,event_name,prompt_event", CASES)
def test_plugin_hooks(plugin, agent, fixture, event_name, prompt_event, cli_env, stack, tmp_path, client):
    transcript = fake_secrets.render(fixture, tmp_path)
    sid = f"{agent}-s1"
    if agent == "antigravity":
        base = {"conversationId": sid, "workspacePaths": [str(tmp_path)], "transcriptPath": str(transcript)}
    else:
        base = {"session_id": sid, "cwd": str(tmp_path), "transcript_path": str(transcript)}
    brief = "사용자님. 한국어로 답한다."
    client.set_brief("shared", brief)
    out = _hook(plugin, agent, "session-start", base, cli_env)
    if agent in BRIEF_FILES:  # 파일로 읽으므로 대화에는 넣지 않는다 (두 번 들어가지 않게)
        assert out == {}
        assert brief in (Path(cli_env["HOME"]) / BRIEF_FILES[agent]).read_text("utf-8")
    else:
        assert brief in out["hookSpecificOutput"]["additionalContext"]

    _hook(plugin, agent, "stop", base, cli_env)
    _hook(plugin, agent, "stop", base, cli_env)  # 두 번 불러도 같은 줄은 다시 안 올림
    n = int(stack.sql(f"select count(*) from memory_raw_lines where session_id='{sid}'"))
    expected = {"claude.jsonl": 3, "codex.jsonl": 4, "antigravity.jsonl": 2}[fixture]
    assert n == expected
    assert stack.sql(f"select distinct agent from memory_raw_lines where session_id='{sid}'") == agent
    stored = stack.sql(f"select string_agg(text, ' ') from memory_raw_lines where session_id='{sid}'")
    assert not any(v in stored for v in fake_secrets.TOKENS.values())

    client.remember(f"[work/{agent}-plugin] {agent} 플러그인 검증용 사실: 포트는 8891", idempotency_key=f"plug:{agent}", repo=tmp_path.name)
    prompt = (
        {"prompt": f"{agent} 플러그인 검증용 포트가 몇 번이지?"}
        if agent != "antigravity"
        else {"lastUserInput": f"{agent} 플러그인 검증용 포트가 몇 번이지?"}
    )
    out = _hook(plugin, agent, prompt_event, {**base, **prompt}, cli_env)
    if agent == "antigravity":
        text = out["injectSteps"][0]["systemMessage"]["systemMessage"]
    else:
        assert out["hookSpecificOutput"]["hookEventName"] == event_name
        text = out["hookSpecificOutput"]["additionalContext"]
    assert "8891" in text and text.startswith("<folio-memory>")


def test_plugin_hook_fails_open_when_server_down(tmp_path):
    env = {
        "PATH": "/usr/bin:/bin",
        "FOLIO_MEMORY_URL": "http://127.0.0.1:9",
        "FOLIO_MEMORY_API_KEY": "x",
        "FOLIO_MEMORY_STATE_DIR": str(tmp_path),
        "HOME": str(tmp_path),
    }
    r = subprocess.run(
        ["python3", str(PLUGINS / "claude-code" / "bin" / "folio-memory"), "hook", "user-prompt", "--agent", "claude-code"],
        input=json.dumps({"session_id": "x", "prompt": "서버가 꺼져 있어도 막히면 안 된다"}),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert r.returncode == 0 and r.stdout == ""
    assert "failed" in (tmp_path / "hook.log").read_text()


@pytest.mark.parametrize("plugin", ["claude-code", "codex", "antigravity"])
def test_plugin_manifests_point_to_real_files(plugin):
    base = PLUGINS / plugin
    texts = [p.read_text() for p in base.rglob("*.json") if "lib" not in p.parts]
    for t in texts:
        json.loads(t)
        assert "bin/folio-memory" in t or "folio-memory" in t
    assert (base / "bin" / "folio-memory").stat().st_mode & 0o111


@pytest.mark.parametrize("plugin", ["claude-code", "codex", "antigravity"])
def test_mcp_bridge_from_plugin(plugin, cli_env, client):
    client.remember("[work/mcp-bridge] MCP 다리로 찾을 사실: 리랭커 후보 30개", idempotency_key="mcp:bridge")
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "memory_search", "arguments": {"query": "MCP 다리 리랭커 후보"}},
        },
    ]
    r = subprocess.run(
        ["python3", str(PLUGINS / plugin / "bin" / "folio-memory"), "mcp"],
        input="\n".join(json.dumps(m) for m in msgs) + "\n",
        capture_output=True,
        text=True,
        env=cli_env,
        timeout=30,
    )
    out = [json.loads(ln) for ln in r.stdout.splitlines()]
    assert [o["id"] for o in out] == [1, 2, 3]
    assert out[0]["result"]["serverInfo"]["name"] == "folio-memory"
    assert {t["name"] for t in out[1]["result"]["tools"]} == {
        "memory_search",
        "memory_related",
        "memory_page",
        "memory_remember",
        "memory_history",
        "memory_brief",
        "memory_brief_update",
    } | {t["name"] for t in INBOX_TOOLS}
    assert "리랭커 후보 30개" in out[2]["result"]["content"][0]["text"]


# ── 우편함 (가짜 folio server, docker 필요 없음) ──
@pytest.fixture
def folio():
    f = FakeFolio()
    yield f
    f.close()


def _inbox_env(folio, tmp_path, **extra) -> dict:
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path),
        "FOLIO_MEMORY_CONFIG": str(tmp_path / "none.json"),
        "FOLIO_MEMORY_URL": folio.url + "/memory",
        "FOLIO_MEMORY_SERVER_URL": folio.url,
        "FOLIO_MEMORY_API_KEY": KEY,
        "FOLIO_MEMORY_STATE_DIR": str(tmp_path / "state"),
        "FOLIO_MEMORY_INBOX_DESKTOP_NOTICE": "false",
        **extra,
    }


def test_claude_stop_hook_wakes_session_on_new_letter(folio, tmp_path):
    """hooks.json 의 Stop › inbox-watch 를 실제로 돌린다: 새 편지면 2로 끝나며 stderr에 알림, 같은 편지로는 다시 안 깨움."""
    hooks = json.loads((PLUGINS / "claude-code" / "hooks" / "hooks.json").read_text())
    watch = [h for g in hooks["hooks"]["Stop"] for h in g["hooks"] if "inbox-watch" in h["command"]]
    assert len(watch) == 1 and watch[0]["asyncRewake"] is True and watch[0]["timeout"] > MAX_LIFETIME_SECONDS
    cmd = watch[0]["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(PLUGINS / "claude-code"))
    folio.deliver("research-bot", "배포 확인 부탁")
    payload = json.dumps({"session_id": "w1", "cwd": str(tmp_path)})
    r = subprocess.run(cmd, shell=True, input=payload, capture_output=True, text=True, env=_inbox_env(folio, tmp_path), timeout=30)
    assert r.returncode == 2 and r.stdout == ""
    assert "새 편지 1통" in r.stderr and "research-bot" in r.stderr and "배포 확인 부탁" not in r.stderr  # 내용은 넣지 않는다
    again = subprocess.run(
        cmd,
        shell=True,
        input=payload,
        capture_output=True,
        text=True,
        env=_inbox_env(folio, tmp_path, FOLIO_MEMORY_INBOX_WATCH_LIFETIME="1"),
        timeout=30,
    )
    assert (again.returncode, again.stderr) == (0, "")


def test_codex_package_is_complete():
    """Codex가 읽는 파일들이 서로 맞물리는지: 마켓 → 플러그인 폴더 → 훅·MCP·스킬."""
    repo = PLUGINS.parent
    (entry,) = json.loads((repo / ".agents" / "plugins" / "marketplace.json").read_text())["plugins"]
    base = repo / entry["source"]["path"]
    manifest = json.loads((base / ".codex-plugin" / "plugin.json").read_text())
    assert manifest["name"] == entry["name"]
    for skill in ("remember", "search", "folio-setup"):
        assert (base / manifest["skills"] / skill / "SKILL.md").is_file()
    assert base / manifest["onboardingSkill"] == base / manifest["skills"] / "folio-setup" / "SKILL.md"
    ui = manifest["interface"]
    for field in ("composerIcon", "logo"):
        assert (base / ui[field]).is_file()
    assert ui["defaultPrompt"] and all(prompt.strip() for prompt in ui["defaultPrompt"])
    server = json.loads((base / manifest["mcpServers"]).read_text())["mcpServers"]["folio-memory"]
    assert (base / server["cwd"] / server["args"][0]).is_file()
    assert "FOLIO_MEMORY_API_KEY" in server["env_vars"]  # Codex는 적어 준 환경 변수만 MCP 서버에 넘긴다
    hooks = json.loads((base / manifest["hooks"]).read_text())["hooks"]
    handlers = {event: [h for g in groups for h in g["hooks"]] for event, groups in hooks.items()}
    for h in (h for hs in handlers.values() for h in hs):
        assert h["command"].startswith('python3 "${PLUGIN_ROOT}/bin/folio-memory" hook ') and h["command"].endswith("--agent codex")
    for event in ("SessionStart", "UserPromptSubmit"):
        assert handlers[event][0]["additionalContextLimit"] == 0  # 처음 값이면 긴 브리프가 2,500토큰에서 잘린다
    assert handlers["SessionEnd"][0]["timeout"] <= 3  # Codex가 받는 최대


def test_antigravity_prompt_hook_tells_unread_count(folio, tmp_path):
    """agy에는 깨우는 훅이 없다: 질문 때(PreInvocation) 안 읽은 편지가 늘었으면 한 줄을 넣는다."""
    folio.deliver("research-bot")
    folio.deliver("home-server")
    payload = {"conversationId": "g1", "lastUserInput": "오늘 할 일 정리해 줄래요?", "workspacePaths": [str(tmp_path)]}
    r = subprocess.run(
        ["python3", str(PLUGINS / "antigravity" / "bin" / "folio-memory"), "hook", "pre-invocation", "--agent", "antigravity"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=_inbox_env(folio, tmp_path),
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    text = json.loads(r.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "안 읽은 편지가 2통" in text
