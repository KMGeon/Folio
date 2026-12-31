"""브리프(나 프로필 + 에이전트 칸)을 AI마다 전달하기. 모두 임시 HOME에서만 돈다."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from folio_memory import brief_file, cli, hooks
from folio_memory.client import MemoryClient
from folio_memory.config import Config
from folio_memory.transport import FolioMemoryError

SHARED = "## 나\n- 노트북을 쓴다\n\n## 선호\n- 표를 좋아한다"
DATA = {"shared": SHARED, "agent": "laptop", "agent_body": "작업 폴더는 ~/work", "agent_version": 1}
EMPTY = {"shared": "", "agent": None, "agent_body": "", "agent_version": 0}
KIMI = Path(__file__).resolve().parents[3] / "integrations" / "kimi"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("FOLIO_MEMORY_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for name in ("CLAUDE_CONFIG_DIR", "KIMI_CODE_HOME", "CODEX_HOME", "FOLIO_MEMORY_SKIP_DIRS", "FOLIO_MEMORY_SERVER_URL"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path / "home"


class Server(MemoryClient):
    def __init__(self, data, name=None):
        super().__init__(config=Config("http://x", "k", agent=name))
        self.data = data

    def brief(self, agent=None):
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


def start(agent, data=DATA, source="startup", session="s1", name=None, **extra):
    """세션 시작 훅을 돌리고, 대화에 들어간 글을 돌려준다 (없으면 None)."""
    ids = {"conversationId": session} if agent == "antigravity" else {"session_id": session, "source": source}
    out = hooks.run("session-start", agent, json.dumps({**ids, **extra}), Server(data, name))
    if agent == "antigravity":
        return out["injectSteps"][0]["systemMessage"]["systemMessage"] if out else None
    return out["hookSpecificOutput"]["additionalContext"] if out else None


def rules(home, agent):
    return home / {"claude-code": ".claude", "antigravity": ".gemini/config"}[agent] / "rules" / "folio-profile.md"


def kimi_md(home):
    return home / ".kimi-code" / "AGENTS.md"


DOWN = FolioMemoryError(0, "cannot reach")
FILE_AGENTS = ["claude-code", "antigravity"]


# ── 어디로 가나 ──
@pytest.mark.parametrize("agent", FILE_AGENTS)
def test_rules_file_is_written_and_nothing_goes_to_the_conversation(home, agent):
    assert start(agent) is None
    text = rules(home, agent).read_text()
    assert SHARED in text and "# laptop 전용\n작업 폴더는 ~/work" in text
    assert not (home / ".claude" / "CLAUDE.md").exists()


def test_every_agent_gets_the_same_text_with_the_notice_on_the_shared_part_only(home):
    """공용 칸은 참고 정보, 에이전트 칸은 그 에이전트의 지침이다."""
    for agent in (*FILE_AGENTS, "kimi"):
        assert start(agent) is None
    texts = [rules(home, a).read_text() for a in FILE_AGENTS] + [
        kimi_md(home).read_text(),
        start("codex"),
        hooks.format_brief(DATA, "hermes"),
    ]
    for text in texts:
        assert text.count(f"# 공용\n{brief_file.NOTICE}\n\n{SHARED}\n\n# laptop 전용\n작업 폴더는 ~/work") == 1
        assert text.count(brief_file.NOTICE) == 1 and "이 에이전트의 지침" in text.split("# laptop 전용")[1]
        assert "드림이 대화를 보고 자동으로 고친다" in text and "웹 /brief에서만" not in text
    assert brief_file.NOTICE not in str(hooks.format_brief({**DATA, "shared": ""}, "hermes"))


def test_antigravity_rule_starts_with_its_front_matter_and_fits_the_limit(home):
    start("antigravity", {**DATA, "shared": "가" * 3000, "agent_body": "나" * 3000})
    raw = rules(home, "antigravity").read_bytes()
    assert raw.startswith(b"---\ntrigger: always_on\n") and len(raw) < 24_000


def test_claude_config_dir_moves_the_rules_file(home, monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "profile"))
    start("claude-code")
    assert SHARED in (tmp_path / "profile" / "rules" / "folio-profile.md").read_text()
    assert not (home / ".claude").exists()


# ── CLAUDE.md가 이미 가져오면 그 길만 쓴다 ──
def import_line():
    return f"@{brief_file.path('claude-code')}"


@pytest.mark.parametrize("line", ["{}", "브리프는 {} 를 본다", "- {}", "참고: {}."])
def test_existing_import_is_kept_and_the_rules_file_goes_away(home, line):
    start("claude-code")
    md = home / ".claude" / "CLAUDE.md"
    md.write_text("내 지침\n\n" + line.format(import_line()) + "\n")
    before = md.read_bytes()
    assert start("claude-code", {**DATA, "shared": "새 글"}) is None
    assert not rules(home, "claude-code").exists() and md.read_bytes() == before
    assert "새 글" in brief_file.path("claude-code").read_text()


@pytest.mark.parametrize("text", ["```\n{}\n```", "`{}`", "<!-- {} -->", "<!--\n{}\n-->"])
def test_a_path_that_claude_does_not_import_still_gets_the_rules_file(home, text):
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text(text.format(import_line()))
    assert start("claude-code") is None and rules(home, "claude-code").exists()


@pytest.mark.parametrize("depth,found", [(4, True), (5, False)])
def test_import_chain_is_followed_as_far_as_claude_does(home, depth, found):
    (home / ".claude").mkdir()
    chain = [home / ".claude" / "CLAUDE.md", *(home / f"c{i}.md" for i in range(1, depth))]
    for here, after in zip(chain, [*(f"@{c}" for c in chain[1:]), import_line()], strict=True):
        here.write_text(after)
    assert brief_file.imported("claude-code") is found


def test_users_own_rules_file_survives_an_import(home):
    f = rules(home, "claude-code")
    f.parent.mkdir(parents=True)
    f.write_text("내가 쓴 규칙\n")
    (home / ".claude" / "CLAUDE.md").write_text(import_line())
    assert start("claude-code") is None
    assert f.read_text() == "내가 쓴 규칙\n"


# ── 사용자의 파일을 지킨다 ──
@pytest.mark.parametrize("agent", FILE_AGENTS)
def test_users_file_of_the_same_name_is_left_alone(home, agent):
    f = rules(home, agent)
    f.parent.mkdir(parents=True)
    f.write_text("내가 쓴 규칙\n")
    assert SHARED in start(agent)  # 파일로 못 가니 대화로 간다
    assert f.read_text() == "내가 쓴 규칙\n"


@pytest.mark.parametrize("agent", FILE_AGENTS)
def test_link_and_mode_are_kept_and_same_text_is_not_rewritten(home, agent):
    f, real = rules(home, agent), home / "real.md"
    start(agent)
    f.replace(real)
    f.symlink_to(real)
    real.chmod(0o640)
    start(agent, {**DATA, "shared": "바뀐 글"})
    assert f.is_symlink() and "바뀐 글" in real.read_text() and real.stat().st_mode & 0o777 == 0o640
    before = real.stat()
    start(agent, {**DATA, "shared": "바뀐 글"})
    after = real.stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)
    assert [p.name for p in (*f.parent.iterdir(), *home.iterdir()) if p.name.endswith(".tmp")] == []


# ── 서버 오류와 정말 빈 칸 ──
BROKEN = [
    DOWN,
    FolioMemoryError(500, "boom"),
    None,
    {},
    [],
    {"detail": "x"},
    {"USER": "나", "MEMORY": "글"},
    {"shared": None, "agent": None},
]


@pytest.mark.parametrize("answer", BROKEN)
@pytest.mark.parametrize("agent", [*FILE_AGENTS, "kimi"])
def test_a_failed_answer_keeps_the_last_file(home, agent, answer):
    start(agent)
    f = kimi_md(home) if agent == "kimi" else rules(home, agent)
    before = f.read_bytes()
    assert start(agent, answer, session="s2") is None
    assert f.read_bytes() == before


@pytest.mark.parametrize("answer", BROKEN)
def test_codex_gets_the_last_text_when_the_server_fails(answer):
    assert start("codex", answer) is None  # 받은 적이 없으면 넣을 것도 없다
    first = start("codex")
    assert start("codex", answer, session="s2") == first


def _own(name):
    return {"shared": SHARED, "agent": name, "agent_body": f"{name}의 지침", "agent_version": 1}


@pytest.mark.parametrize("agent", [*FILE_AGENTS, "codex"])
def test_two_names_of_one_tool_get_only_their_own_last_text(home, agent):
    if agent != "codex":  # 사용자가 만든 파일이 있으면 이 AI도 대화로 받는다
        rules(home, agent).parent.mkdir(parents=True)
        rules(home, agent).write_text("내가 쓴 규칙\n")
    first = {name: start(agent, _own(name), name=name) for name in ("laptop", "home-server")}
    for name, text in first.items():
        assert f"{name}의 지침" in text and start(agent, DOWN, session="s2", name=name) == text
    assert start(agent, DOWN, session="s2", name="research-bot") is None  # 받아 둔 글이 없으면 남의 글을 넣지 않는다


def test_a_name_does_not_take_the_text_kept_without_one():
    unnamed = start("codex")
    assert start("codex", DOWN, session="s2", name="laptop") is None
    start("codex", _own("laptop"), name="laptop")
    assert start("codex", DOWN, session="s3") == unnamed  # 이름을 정하지 않은 설치는 전에 받은 글 그대로


def test_the_imported_file_is_written_with_a_name_too(home):
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text(f"@{brief_file.path('claude-code')}\n")
    assert start("claude-code", _own("laptop"), name="laptop") is None
    assert "laptop의 지침" in brief_file.path("claude-code").read_text()
    assert not rules(home, "claude-code").exists()


@pytest.mark.parametrize("own", ["이 도구의 지침", ""])
@pytest.mark.parametrize("agent", [*FILE_AGENTS, "codex", "kimi"])
def test_without_a_name_nothing_says_the_agent_can_edit_its_part(home, monkeypatch, agent, own):
    """이름을 밝히지 않으면 server가 칸을 고치게 해 주지 않는다. 할 수 없는 일을 시키지 않는다."""

    def brief(self, agent=None):
        return {"shared": SHARED, "agent": agent, "agent_body": own if agent else ""}

    monkeypatch.setattr(Server, "brief", brief)
    said = start(agent)
    text = said if agent == "codex" else (kimi_md(home) if agent == "kimi" else rules(home, agent)).read_text()
    assert SHARED in text and "memory_brief_update" not in text
    assert (f"# {agent} 전용\n{own}" in text) if own else ("전용" not in text)


@pytest.mark.parametrize("agent", FILE_AGENTS)
def test_a_really_empty_answer_clears_our_file_only(home, agent):
    assert start(agent, EMPTY) is None and not rules(home, agent).exists()
    start(agent)
    assert start(agent, EMPTY) is None  # 링크와 권한을 지키려고 파일은 두고 글만 비운다
    assert "노트북" not in rules(home, agent).read_text()


def test_a_text_kept_by_an_older_plugin_gets_the_notice():
    file = brief_file.path("codex")
    file.parent.mkdir(parents=True)
    file.write_text(f"{brief_file.HEADER}\n\n## 공용\n옛 글\n\n## laptop 전용\n내 칸\n")
    assert f"## 공용\n{brief_file.NOTICE}\n\n옛 글\n\n## laptop 전용\n내 칸" in start("codex", DOWN)


# ── 상태 폴더에 못 써도 브리프는 간다 ──
@pytest.fixture(params=["읽기 전용", "만들 수 없음"])
def no_state(request, tmp_path, monkeypatch):
    """부르면 그때부터 상태 폴더에 쓸 수 없다."""
    state = tmp_path / "locked"
    if request.param == "읽기 전용":
        state.mkdir()
        state.chmod(0o500)
    else:
        state.write_text("폴더가 아니다")
    yield lambda: monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(state))
    state.chmod(0o700)


@pytest.mark.parametrize("agent", [*FILE_AGENTS, "kimi"])
def test_the_agents_file_is_updated_without_a_state_folder(home, agent, no_state):
    start(agent)
    no_state()
    assert start(agent, {**DATA, "shared": "바뀐 글"}) is None
    assert "바뀐 글" in (kimi_md(home) if agent == "kimi" else rules(home, agent)).read_text()


@pytest.mark.parametrize("agent", [*FILE_AGENTS, "codex"])
def test_the_conversation_gets_the_text_without_a_state_folder(home, agent, no_state):
    if agent != "codex":  # 사용자가 만든 파일이 있어 대화로 가야 한다
        rules(home, agent).parent.mkdir(parents=True)
        rules(home, agent).write_text("내가 쓴 규칙\n")
    no_state()
    assert SHARED in start(agent)


def test_an_import_that_cannot_be_written_falls_back_to_the_conversation(home, no_state):
    no_state()
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text(f"@{os.environ['FOLIO_MEMORY_STATE_DIR']}/brief/claude-code.md\n")
    assert SHARED in start("claude-code")


# ── 한 세션에 한 번 ──
def test_codex_resume_does_not_repeat_what_the_session_already_has():
    assert start("codex")
    assert start("codex", source="resume") is None
    assert "바뀐 글" in start("codex", {**DATA, "shared": "바뀐 글"}, source="resume")
    assert start("codex", {**DATA, "shared": "바뀐 글"}, source="compact")  # 압축하면 앞의 글이 사라진다


def test_private_folder_rule_is_unchanged(home, tmp_path, monkeypatch):
    """가린 폴더에서도 프로필은 받는다. 폴더 이름이나 질문은 나가지 않는다."""
    monkeypatch.setenv("FOLIO_MEMORY_SKIP_DIRS", str(tmp_path))
    client, sent = MemoryClient(config=Config("http://x", "k")), []
    monkeypatch.setattr(client, "request", lambda *a, **k: sent.append((a, k)) or DATA)
    hooks.run("session-start", "claude-code", json.dumps({"session_id": "s", "cwd": str(tmp_path / "secret")}), client)
    assert SHARED in rules(home, "claude-code").read_text() and "secret" not in str(sent)


# ── Kimi: AGENTS.md 안의 우리 구역만 ──
def _parts(raw: bytes):
    head, _, rest = raw.partition(brief_file.START.encode())
    body, _, tail = rest.partition(brief_file.END.encode())
    return head, body, tail


@pytest.mark.parametrize("mine", ["", "# 내 지침\n", "끝 줄바꿈 없음", "윈도우\r\n줄\r\n", "\ufeff머리\n\n\n"])
def test_kimi_section_never_touches_the_users_text(home, mine):
    f = kimi_md(home)
    f.parent.mkdir()
    f.write_bytes(mine.encode())
    start("kimi")
    head, body, tail = _parts(f.read_bytes())
    assert head.startswith(mine.encode()) and head[len(mine.encode()) :].strip() == b"" and SHARED.encode() in body
    f.write_bytes(head + brief_file.START.encode() + body + brief_file.END.encode() + tail + "내 아래 글\r\n".encode())
    for data, want in (({**DATA, "shared": "바뀐 글"}, "바뀐 글"), (EMPTY, ""), (DATA, SHARED)):
        start("kimi", data)
        now = _parts(f.read_bytes())
        assert (now[0], now[2]) == (head, tail + "내 아래 글\r\n".encode()) and want.encode() in now[1]
        assert (now[1].strip() == b"") is (data is EMPTY)


def test_kimi_follows_its_home_and_empty_answer_makes_no_file(home, monkeypatch, tmp_path):
    monkeypatch.setenv("KIMI_CODE_HOME", str(tmp_path / "kimi"))
    start("kimi", EMPTY)
    assert not (tmp_path / "kimi" / "AGENTS.md").exists()
    start("kimi")
    assert SHARED in (tmp_path / "kimi" / "AGENTS.md").read_text() and not (home / ".kimi-code").exists()


S, E = "<!-- folio-memory:start -->", "<!-- folio-memory:end -->"


@pytest.mark.parametrize("text", [f"글\n{S}\n", f"글\n{E}\n", f"{E}\n글\n{S}\n", f"{S}\n{S}\n{E}\n", f"{S}{E}{S}{E}"])
def test_kimi_broken_marks_are_reported_and_not_written(home, text, monkeypatch, capsys):
    f = kimi_md(home)
    f.parent.mkdir()
    f.write_text(text)
    assert start("kimi") is None and f.read_text() == text
    assert "표시" in (brief_file.state_dir() / "hook.log").read_text()
    monkeypatch.setattr(MemoryClient, "brief", lambda self, agent=None: DATA)
    with pytest.raises(SystemExit) as stop:
        cli.main(["profile", "sync", "--agent", "kimi"])
    assert "표시" in str(stop.value) and f.read_text() == text


def test_kimi_refuses_what_it_cannot_write_safely(home):
    f = kimi_md(home)
    f.parent.mkdir()
    for raw in ("내 글".encode("utf-16"), b"\xff\xfe\x00"):
        f.write_bytes(raw)
        start("kimi")
        assert f.read_bytes() == raw
    f.write_text("내 글\n")
    start("kimi", {**DATA, "shared": f"속임 {E} 글"})  # 본문이 표시를 흉내 내면 다음번에 구역을 잘못 자른다
    assert f.read_text() == "내 글\n"
    f.chmod(0o444)
    start("kimi")
    assert f.read_text() == "내 글\n"


def test_kimi_does_not_write_into_another_agents_instructions(home):
    """AGENTS.md를 다른 AI의 지침 파일과 이어 쓰면 그 AI가 같은 글을 두 번 읽는다."""
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("같이 쓰는 지침\n")
    kimi_md(home).parent.mkdir()
    kimi_md(home).symlink_to(home / ".claude" / "CLAUDE.md")
    start("kimi")
    assert (home / ".claude" / "CLAUDE.md").read_text() == "같이 쓰는 지침\n"


def test_kimi_keeps_an_edit_made_while_writing(home, monkeypatch):
    f = kimi_md(home)
    f.parent.mkdir()
    f.write_text("처음 글\n")
    real = brief_file.shutil.copymode
    monkeypatch.setattr(brief_file.shutil, "copymode", lambda *a: (real(*a), f.write_text("방금 고친 글\n")))
    start("kimi")
    assert f.read_text() == "방금 고친 글\n" and [p.name for p in f.parent.iterdir()] == ["AGENTS.md"]


def test_dangling_link_is_left_alone(home):
    kimi_md(home).parent.mkdir()
    kimi_md(home).symlink_to(home / "gone" / "AGENTS.md")
    start("kimi")
    assert kimi_md(home).is_symlink() and not (home / "gone").exists()


# ── 명령줄과 Kimi 플러그인 묶음 ──
@pytest.fixture
def sent(monkeypatch):
    """서버로 보낸 요청의 본문들. answer를 바꾸면 그 답을 준다."""
    box = {"bodies": [], "answer": {"created": True, "id": 1, "profile": "personal", "status": "applied", "brief_version": 4}}

    def request(self, method, path, body=None, query=None, timeout=None):
        box["bodies"].append(body)
        return box["answer"]

    monkeypatch.setattr(MemoryClient, "request", request)
    return box


def test_remember_says_who_said_it(sent):
    cli.main(["remember", "표를 좋아한다"])  # 사람이 치는 명령이다
    cli.main(["remember", "표를 좋아한다", "--inferred"])
    MemoryClient().remember("표를 좋아한다")
    assert [b.get("origin", "없음") for b in sent["bodies"]] == ["user", "inferred", "없음"]
    # 짐작으로 남긴 글을 나중에 직접 말하면 중복으로 버려지지 않는다
    assert len({b["idempotency_key"] for b in sent["bodies"]}) == 3


def test_brief_set_sends_the_version_it_read(sent, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("고친 글"))
    assert cli.main(["brief", "set", "shared", "--base-version", "0"]) == 0
    MemoryClient().set_brief("shared", "글")
    assert sent["bodies"] == [{"scope": "shared", "body": "고친 글", "base_version": 0}, {"scope": "shared", "body": "글"}]
    sent["answer"] = {"status": "stale"}
    monkeypatch.setattr("sys.stdin", io.StringIO("고친 글"))
    assert cli.main(["brief", "set", "shared", "--base-version", "3"]) == 2
    assert "저장하지 않았습니다" in capsys.readouterr().err


def test_cli_profile_sync(home, monkeypatch, capsys):
    monkeypatch.setattr(MemoryClient, "brief", lambda self, agent=None: DATA)
    assert cli.main(["--json", "profile", "sync", "--agent", "kimi"]) == 0
    assert json.loads(capsys.readouterr().out) == {"agent": "kimi", "file": str(kimi_md(home)), "changed": True}
    assert cli.main(["--json", "profile", "sync", "--agent", "kimi"]) == 0
    assert json.loads(capsys.readouterr().out)["changed"] is False

    def down(self, agent=None):
        raise DOWN

    before = kimi_md(home).read_bytes()
    monkeypatch.setattr(MemoryClient, "brief", down)
    assert cli.main(["profile", "sync", "--agent", "kimi"]) == 2 and kimi_md(home).read_bytes() == before


def test_kimi_plugin_hook_runs_from_its_folder(home, tmp_path):
    manifest = json.loads((KIMI / "kimi.plugin.json").read_text())
    (hook,) = manifest["hooks"]
    assert set(hook) <= {"event", "matcher", "command", "timeout"} and hook["event"] == "SessionStart"
    env = {**os.environ, "KIMI_CODE_HOME": str(tmp_path / "kimi"), "FOLIO_MEMORY_URL": "http://127.0.0.1:9", "FOLIO_MEMORY_API_KEY": "x"}
    payload = json.dumps({"hook_event_name": "SessionStart", "session_id": "k1", "source": "startup", "cwd": str(tmp_path)})
    command = hook["command"].replace("python3", sys.executable, 1)
    r = subprocess.run(command, shell=True, cwd=KIMI, input=payload, capture_output=True, text=True, env=env, timeout=30)
    assert (r.returncode, r.stdout) == (0, "")
    assert "kimi brief" in (tmp_path / "state" / "hook.log").read_text() and not (tmp_path / "kimi").exists()
