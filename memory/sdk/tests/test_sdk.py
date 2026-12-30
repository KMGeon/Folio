import io
import json
import os
import subprocess
from pathlib import Path

import fake_secrets
import pytest

from folio_memory import cli, hooks, mcp_stdio, transcripts
from folio_memory.client import Hit, MemoryClient
from folio_memory.config import Config, load_config, save_config
from folio_memory.redaction import MASK, redact

FX = Path(__file__).parent / "fixtures"


@pytest.fixture
def claude_fx(tmp_path):
    """가짜 비밀값을 채운 Claude Code 대화 기록."""
    return fake_secrets.render("claude.jsonl", tmp_path)


# ── 가리기 ──
@pytest.mark.parametrize(
    "secret",
    sorted(fake_secrets.TOKENS.values()),
)
def test_redact_tokens(secret):
    out = redact(f"값은 {secret} 입니다")
    assert secret not in out and MASK in out


def test_redact_assignments_and_urls():
    # 아래 값은 fake_secrets가 실행 때 조립한다. allow-secret: 가리기 규칙 자체를 시험하는 줄
    fs = fake_secrets
    assert redact(f"password={fs.PASSWORD}") == "password=" + MASK  # allow-secret
    assert redact(f'"api_key": "{fs.API_KEY_VALUE}"') == '"api_key": "' + MASK + '"'  # allow-secret
    url = f"postgresql://user:{fs.DB_PASSWORD}@db:5432/x"  # allow-secret
    assert redact(url) == "postgresql://user:" + MASK + "@db:5432/x"
    assert redact(f"Authorization: Bearer {fs.BEARER}") == "Authorization: Bearer " + MASK
    plain = "포트는 8890, 모델은 voyage-4-lite, 커밋 9448aae"
    assert redact(plain) == plain


@pytest.mark.parametrize(
    "name",
    ["SERVER_DB_PASSWORD", "MY_API_KEY", "AWS_SECRET_ACCESS_KEY", "SECRET_KEY", "clientSecret", "dbPassword", "x-auth-token", "GH_TOKEN"],
)
@pytest.mark.parametrize("sep", ["=", ": ", '": "'])
def test_redact_assignment_with_longer_names(name, sep):
    value = fake_secrets.PASSWORD
    assert redact(f"export {name}{sep}{value} 끝") == f"export {name}{sep}{MASK} 끝"


@pytest.mark.parametrize("text", ["max_tokens: 32000000", "folio_memory_server.worker.runner", "비밀번호를 바꿨다", "a-b-" * 5000])
def test_redact_leaves_ordinary_text(text):
    assert redact(text) == text


def test_prompt_is_redacted_before_it_leaves(monkeypatch, tmp_path):
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path))
    client, sent = MemoryClient(config=Config(url="http://x", api_key="k", profile=None, timeout=1)), []
    monkeypatch.setattr(client, "request", lambda m, p, body=None, **kw: sent.append(body) or {"results": []})
    # 키가 4,000자 경계에 걸쳐도 앞부분이 새지 않는다
    prompt = "가" * 3980 + " " + fake_secrets.GITHUB
    inp = {"prompt": prompt, "subagent": False, "first_invocation": True, "session_id": "s", "cwd": str(tmp_path)}
    hooks.on_user_prompt(client, "claude-code", inp)
    assert sent and fake_secrets.GITHUB[:12] not in sent[0]["query"]


def test_private_folders_send_nothing(monkeypatch, tmp_path, claude_fx):
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path / "state"))
    secret, other = tmp_path / "secret", tmp_path / "other"
    (secret / "deep").mkdir(parents=True)
    other.mkdir()
    monkeypatch.setenv("FOLIO_MEMORY_SKIP_DIRS", str(secret))
    client, sent = MemoryClient(config=Config(url="http://x", api_key="k", profile=None, timeout=1)), []
    monkeypatch.setattr(client, "request", lambda m, p, body=None, **kw: sent.append(p) or {"results": [], "inserted": 0, "duplicates": 0})
    ask = {
        "prompt": "이 회사 계약 내용을 알려 줘",
        "subagent": False,
        "first_invocation": True,
        "session_id": "s",
        "cwd": str(secret / "deep"),
    }
    stop = {"transcript_path": str(claude_fx), "session_id": "s", "subagent": False, "cwd": str(secret)}
    assert hooks.on_user_prompt(client, "claude-code", ask) is None
    hooks.on_stop(client, "claude-code", stop)
    hooks.on_stop(client, "claude-code", {**stop, "cwd": str(other)})  # 다른 폴더로 옮겨도 앞의 말은 올라가지 않는다
    hooks.on_stop(client, "claude-code", {**stop, "ending": True})
    assert sent == []
    hooks.on_user_prompt(client, "claude-code", {**ask, "cwd": str(other)})
    assert len(sent) == 1


# ── 대화 기록 ──
def _git(cwd, *args):
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "PATH": os.environ["PATH"], "HOME": str(cwd)}
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True, capture_output=True, env=env)


def test_repo_name_comes_from_the_repository_not_the_worktree_folder(tmp_path, monkeypatch):
    """워크트리 폴더 이름(별명)이 저장소 이름으로 올라가면 같은 저장소의 기억이 별명마다 다른 프로젝트로 갈린다."""
    monkeypatch.setattr(hooks, "GIT_SECONDS", 30)  # 시험 기계가 바빠도 git의 답을 기다린다
    main = tmp_path / "shop-order"
    (main / "src").mkdir(parents=True)
    _git(main, "init", "-q")
    _git(main, "commit", "-q", "--allow-empty", "-m", "first")
    assert hooks.repo_of(str(main)) == "shop-order"
    assert hooks.repo_of(str(main / "src")) == "shop-order"  # 저장소 안의 아래 폴더
    alias = tmp_path / "workspaces" / "bluefin"
    _git(main, "worktree", "add", "-q", str(alias))
    (alias / "deep").mkdir()
    assert hooks.repo_of(str(alias)) == "shop-order"
    assert hooks.repo_of(str(alias / "deep")) == "shop-order"
    other = tmp_path / "elsewhere"
    other.mkdir()
    _git(other, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))  # git 훅 안처럼 다른 저장소를 가리키는 값을 물려받아도 이 폴더의 저장소로 답한다
    assert hooks.repo_of(str(alias)) == "shop-order"


def test_repo_name_for_a_bare_repository_and_outside_git(tmp_path, monkeypatch):
    monkeypatch.setattr(hooks, "GIT_SECONDS", 30)  # 시험 기계가 바빠도 git의 답을 기다린다
    bare = tmp_path / "homelab.git"
    bare.mkdir()
    _git(bare, "init", "-q", "--bare")
    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init", "-q")
    _git(seed, "commit", "-q", "--allow-empty", "-m", "first")
    _git(seed, "push", "-q", str(bare), "HEAD:refs/heads/main")
    tree = tmp_path / "osprey"
    _git(bare, "worktree", "add", "-q", str(tree), "main")
    assert hooks.repo_of(str(tree)) == "homelab"  # 작업 폴더 없는 저장소(<이름>.git)에 단 워크트리
    plain = tmp_path / "notes"
    plain.mkdir()
    assert hooks.repo_of(str(plain)) == "notes"  # git 저장소가 아니면 폴더 이름
    assert hooks.repo_of("") is None


def test_repo_name_of_a_submodule_is_its_own_folder(tmp_path):
    from folio_memory.hooks import _repo_name

    # 서브모듈의 git 폴더는 바깥 저장소의 .git/modules 아래에 있다. 바깥 저장소의 이름을 쓰지 않는다
    assert _repo_name(tmp_path / "outer" / ".git" / "modules" / "lib", tmp_path / "outer" / "lib") == "lib"


def test_parse_claude(claude_fx):
    lines, end = transcripts.parse_claude(str(claude_fx))
    assert [ln["uuid"] for ln in lines] == ["c-u1", "c-a1", "c-u4"]
    assert lines[1]["text"] == "네, compose에 127.0.0.1:8890으로 묶었습니다."
    assert fake_secrets.ANTHROPIC not in lines[2]["text"] and MASK in lines[2]["text"]
    again, end2 = transcripts.parse_claude(str(claude_fx), end)
    assert again == [] and end2 == end


def test_parse_claude_tells_automation_from_the_person(tmp_path):
    """작업 알림과 예약 실행의 지시도 사용자 줄로 적힌다. 사람이 한 말로 올리지 않는다."""
    said = [
        ("task-notification", "<task-notification>끝남</task-notification>"),
        ("human", "표로 보여 줘"),
        (None, "[Orca sent this automation run. No person sent a new message.]\n\n아침 보고를 쓴다"),
        (None, "그대로 진행해"),
    ]
    f = tmp_path / "t.jsonl"
    rows = [
        {"type": "user", "uuid": f"u{i}", "message": {"content": text}, **({"origin": {"kind": kind}} if kind else {})}
        for i, (kind, text) in enumerate(said)
    ]
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    lines, _ = transcripts.parse_claude(str(f))
    assert [ln["role"] for ln in lines] == ["automation", "user", "automation", "user"]


def test_parse_antigravity_ignores_partial_line():
    lines, end = transcripts.parse_antigravity(str(FX / "antigravity.jsonl"))
    assert [(ln["role"], ln["text"]) for ln in lines] == [
        ("user", "운영 배포는 oracle 에서 docker compose로 확정"),
        ("assistant", "확인했습니다. 배포 절차를 기록합니다."),
    ]
    assert end < (FX / "antigravity.jsonl").stat().st_size  # 덜 쓴 마지막 줄은 다음에


def test_parse_codex_reads_only_what_was_said(tmp_path):
    f = fake_secrets.render("codex.jsonl", tmp_path)
    lines, end = transcripts.parse_codex(str(f))
    # 환경 안내·훅이 넣은 글(response_item)은 빠지고, 같은 말이 두 번 들어가지 않는다. 옛 판의 줄도 읽는다
    assert [(ln["role"], ln["uuid"]) for ln in lines[:2]] == [("user", "cx-u1"), ("assistant", "cx-a1")]
    assert lines[0]["text"].endswith("이고 포트는 8891로 확정") and MASK in lines[0]["text"] and fake_secrets.GITHUB not in lines[0]["text"]
    assert [(ln["role"], ln["text"]) for ln in lines[2:]] == [("user", "옛 판이 남긴 질문"), ("assistant", "옛 판이 남긴 답")]
    assert all(ln["uuid"].startswith("codex:") for ln in lines[2:]) and lines[1]["ts"] == "2026-12-26T01:00:03.000Z"
    assert end < f.stat().st_size and transcripts.parse_codex(str(f), end) == ([], end)  # 덜 쓴 마지막 줄은 다음에


def test_detect(claude_fx):
    assert transcripts.detect(str(claude_fx)) == "claude-code"
    assert transcripts.detect(str(FX / "antigravity.jsonl")) == "antigravity"
    assert transcripts.detect(str(FX / "codex.jsonl")) == "codex"


def test_offset_reset_when_file_shrinks(tmp_path, claude_fx):
    f = tmp_path / "t.jsonl"
    f.write_text(claude_fx.read_text())
    _, end = transcripts.parse_claude(str(f))
    f.write_text("")
    assert transcripts.parse_claude(str(f), end) == ([], 0)


# ── 설정 ──
def test_config_file_and_env(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_MEMORY_CONFIG", str(tmp_path / "c.json"))
    monkeypatch.delenv("FOLIO_MEMORY_API_KEY", raising=False)
    monkeypatch.delenv("FOLIO_MEMORY_URL", raising=False)
    p = save_config("http://h:1/", "k123")
    assert oct(p.stat().st_mode)[-3:] == "600"
    c = load_config()
    assert (c.url, c.api_key) == ("http://h:1", "k123")
    monkeypatch.setenv("FOLIO_MEMORY_API_KEY", "envkey")
    assert load_config().api_key == "envkey"
    assert load_config(api_key="arg").api_key == "arg"


# ── 훅 (가짜 클라이언트) ──
class FakeClient:
    def __init__(self):
        self.config = Config("http://x", "k")
        self.calls = []

    def brief(self, agent=None):
        self.calls.append(("brief", agent))
        return {"shared": "사용자님. 한국어.", "agent": agent, "agent_body": "context7로 문서를 찾는다." if agent == "claude-code" else ""}

    def recall(self, query, top_k=5, **kw):
        self.calls.append(("recall", query, kw))
        return [Hit("page:1", "포트는 8891", 0.9, "page", "work/folio-memory", "t", None, 3, "folio-memory", "personal", False)]

    def upload_lines(self, sid, lines, **kw):
        self.calls.append(("upload", sid, len(lines), kw))
        return {"inserted": len(lines), "duplicates": 0}


@pytest.fixture(autouse=True)
def _state(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # 진짜 ~/.claude/CLAUDE.md를 보지 않게
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)


@pytest.mark.parametrize("agent", ["claude-code", "codex"])
def test_hook_claude_style(agent):
    c = FakeClient()
    out = hooks.run("session-start", agent, json.dumps({"session_id": "s1", "cwd": "/tmp"}), c)
    if agent == "codex":  # Claude Code는 rules 파일로 읽는다 (test_profile_delivery.py)
        assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart" and "사용자님" in out["hookSpecificOutput"]["additionalContext"]
    out = hooks.run("user-prompt", agent, json.dumps({"session_id": "s1", "cwd": "/tmp", "prompt": "folio-memory 포트가 몇 번이야?"}), c)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "포트는 8891" in ctx and "3일 전" in ctx and "work/folio-memory" in ctx
    # 같은 세션에서 같은 기억은 다시 안 넣음
    assert hooks.run("user-prompt", agent, json.dumps({"session_id": "s1", "cwd": "/tmp", "prompt": "포트 다시 알려줄래 그거?"}), c) == {}
    # 짧은 말·슬래시 명령은 검색 안 함
    n = len(c.calls)
    hooks.run("user-prompt", agent, json.dumps({"session_id": "s1", "prompt": "ㅇㅋ"}), c)
    hooks.run("user-prompt", agent, json.dumps({"session_id": "s1", "prompt": "/compact 지금 정리해줘요"}), c)
    assert len(c.calls) == n


def test_hook_stop_uploads_only_new_lines(tmp_path, claude_fx):
    c = FakeClient()
    t = tmp_path / "t.jsonl"
    rows = claude_fx.read_text().splitlines(True)
    t.write_text("".join(rows[:3]))
    payload = json.dumps({"session_id": "s2", "cwd": str(tmp_path), "transcript_path": str(t)})
    hooks.run("stop", "claude-code", payload, c)
    t.write_text("".join(rows))
    hooks.run("stop", "claude-code", payload, c)
    hooks.run("stop", "claude-code", payload, c)
    uploads = [x for x in c.calls if x[0] == "upload"]
    assert [u[2] for u in uploads] == [2, 1]
    assert uploads[0][3]["agent"] == "claude-code"


@pytest.mark.parametrize("event", ["SessionEnd", "PreCompact"])
def test_hook_asks_for_notes_when_the_session_ends(tmp_path, claude_fx, event):
    """끝날 때는 새 줄이 없어도 알린다. 평소 Stop에서는 알리지 않는다."""
    c = FakeClient()
    payload = {"session_id": "s3", "cwd": str(tmp_path), "transcript_path": str(claude_fx)}
    hooks.run("stop", "claude-code", json.dumps({**payload, "hook_event_name": "Stop"}), c)
    hooks.run("stop", "claude-code", json.dumps({**payload, "hook_event_name": event}), c)
    assert [(u[2], u[3]["flush"]) for u in c.calls if u[0] == "upload"] == [(3, False), (0, True)]


def test_flush_goes_with_the_last_batch(monkeypatch):
    client, sent = MemoryClient(config=Config(url="http://x", api_key="k", profile=None, timeout=1)), []
    reply = {"inserted": 0, "duplicates": 0, "profile": "personal"}
    monkeypatch.setattr(client, "request", lambda m, p, body=None, **kw: sent.append((len(body["lines"]), body.get("flush"))) or reply)
    client.upload_lines("s", [{}] * 5, batch=2, flush=True)
    client.upload_lines("s", [], flush=True)
    client.upload_lines("s", [])
    assert sent == [(2, None), (2, None), (1, True), (0, True)]


def test_hook_antigravity_shape():
    c = FakeClient()
    out = hooks.run(
        "pre-invocation",
        "antigravity",
        json.dumps({"conversationId": "a1", "lastUserInput": "folio-memory 포트가 몇 번이지?", "workspacePaths": ["/tmp"]}),
        c,
    )
    assert out["injectSteps"][0]["systemMessage"]["systemMessage"].startswith("<folio-memory>")
    # 턴 안의 두 번째 호출·하위 대화는 검색 안 함
    assert (
        hooks.run(
            "pre-invocation",
            "antigravity",
            json.dumps({"conversationId": "a1", "invocationNum": 2, "lastUserInput": "다른 질문 입니다 길게"}),
            c,
        )
        == {}
    )
    assert (
        hooks.run(
            "pre-invocation",
            "antigravity",
            json.dumps({"conversationId": "a2", "rootConversationId": "a1", "lastUserInput": "하위 에이전트 질문입니다"}),
            c,
        )
        == {}
    )


def test_hook_never_raises():
    class Broken(FakeClient):
        def recall(self, *a, **k):
            raise RuntimeError("server down")

    assert (
        hooks.run("user-prompt", "claude-code", json.dumps({"session_id": "s", "prompt": "서버가 죽어 있을 때도 괜찮나?"}), Broken()) == {}
    )
    assert hooks.run("user-prompt", "claude-code", "not json", FakeClient()) == {}


def test_hook_unconfigured_is_silent():
    c = FakeClient()
    c.config = Config("http://x", None)
    assert hooks.run("session-start", "claude-code", "{}", c) == {}


# ── 근거 (페이지로 올라온 노트) ──
PAGE_HIT = {
    "id": "page:1",
    "text": "결제 타임아웃을 조정했다",
    "score": 0.91,
    "source_type": "page",
    "page": "work/pay",
    "title": "결제",
    "date": "2026-12-20T00:00:00+00:00",
    "age_days": 3,
    "repo": "shop",
    "profile": "personal",
    "kept": False,
}
EVIDENCE = [
    {"id": "episode:7", "text": "결제 타임아웃은 3월 7일 장애 때문에\n30초에서 47초로 바꿨다", "date": "2026-03-08T09:00:00+00:00"},
    {"id": "episode:9", "text": "결제 재시도는 3번까지", "date": None},
]


def _server_answers(monkeypatch, result):
    monkeypatch.setattr(MemoryClient, "request", lambda self, *a, **k: {"results": [result]})
    return MemoryClient(config=Config(url="http://x", api_key="k", profile=None, timeout=1))


def test_evidence_is_shown_under_its_memory(monkeypatch, capsys):
    """페이지 글에 없는 47초가 근거 노트 줄로 대화와 명령줄에 나온다. 대화에는 들여 쓰지 않는다 (명령줄은 본문처럼 들여 쓴다)."""
    hits = _server_answers(monkeypatch, {**PAGE_HIT, "evidence": EVIDENCE}).recall("결제 타임아웃")
    assert hooks.format_hits(hits).splitlines()[2:-1] == [
        "- [work/pay · 3일 전 · shop] 결제 타임아웃을 조정했다",
        "근거 노트 (2026-03-08): 결제 타임아웃은 3월 7일 장애 때문에 30초에서 47초로 바꿨다",
        "근거 노트: 결제 재시도는 3번까지",
    ]
    assert cli.main(["--url", "http://x", "search", "결제 타임아웃"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "1. [0.91] work/pay · 3일 전 · shop",
        "   결제 타임아웃을 조정했다",
        "   근거 노트 (2026-03-08): 결제 타임아웃은 3월 7일 장애 때문에 30초에서 47초로 바꿨다",
        "   근거 노트: 결제 재시도는 3번까지",
    ]


def test_old_server_answer_without_evidence_reads_the_same(monkeypatch):
    hits = _server_answers(monkeypatch, PAGE_HIT).recall("결제 타임아웃")
    assert hits[0].evidence == []
    assert hooks.format_hits(hits).splitlines()[2:-1] == ["- [work/pay · 3일 전 · shop] 결제 타임아웃을 조정했다"]


def test_hit_says_what_its_score_is_made_of(monkeypatch):
    """점수가 재정렬 모델의 관련도인지 순위로 만든 값인지는 서버가 알려 준다. 옛 서버의 답에는 없다."""
    (new,) = _server_answers(monkeypatch, {**PAGE_HIT, "score_kind": "rank", "similarity": 0.41}).recall("결제 타임아웃")
    assert (new.score, new.score_kind) == (0.91, "rank")
    (old,) = _server_answers(monkeypatch, PAGE_HIT).recall("결제 타임아웃")
    assert (old.score, old.score_kind) == (0.91, None)


# ── 브리프 파일 (유저 CLAUDE.md가 가져오기) ──
def test_session_start_writes_brief_file_and_import_is_added_once(tmp_path):
    from folio_memory import brief_file

    c = FakeClient()
    assert hooks.run("session-start", "claude-code", json.dumps({"session_id": "s1", "source": "startup"}), c) == {}
    assert ("brief", "claude-code") in c.calls
    text = brief_file.path("claude-code").read_text()
    assert text.startswith(brief_file.HEADER) and "# claude-code 전용\ncontext7로 문서를 찾는다." in text

    target, added = brief_file.install("claude-code")
    assert added and target == tmp_path / "home" / ".claude" / "CLAUDE.md"
    assert brief_file.install("claude-code") == (target, False)  # 두 번 넣지 않는다
    assert target.read_text().count(brief_file.import_line("claude-code")) == 1
    # 가져오게 된 뒤: 파일만 새로 쓰고 대화에는 안 넣는다 (CLAUDE.md로 들어가니까)
    assert hooks.run("session-start", "claude-code", json.dumps({"session_id": "s2", "source": "startup"}), c) == {}


def test_session_start_uses_the_tokens_agent_scope():
    """칸은 서버가 정한 에이전트로 정해진다: macbook이라고 답하면 macbook 칸. 에이전트 칸엔 직접 관리 안내가 붙는다."""
    from folio_memory import brief_file

    class DeviceClient(FakeClient):
        def brief(self, agent=None):
            self.calls.append(("brief", agent))
            return {"shared": "사용자님.", "agent": agent or "macbook", "agent_body": "" if agent else "orca 워크트리", "agent_version": 1}

    c = DeviceClient()
    hooks.run("session-start", "claude-code", json.dumps({"session_id": "d1", "source": "startup"}), c)
    assert c.calls == [("brief", None)]  # 토큰에 이름이 있으면 플러그인 이름으로 다시 묻지 않는다
    text = brief_file.path("claude-code").read_text()
    assert "# macbook 전용\norca 워크트리\n\n" + brief_file.OWN_NOTE in text
    empty = brief_file.sections({"shared": "", "agent": "macmini", "agent_body": ""}, "claude-code")
    assert empty == [("macmini 전용", "(비어 있음)\n\n" + brief_file.OWN_NOTE)]  # 비어 있어도 채울 수 있게 안내
    assert brief_file.sections({"shared": "공용만", "agent": None, "agent_body": ""}, "claude-code") == [
        ("공용", f"{brief_file.NOTICE}\n\n공용만")
    ]


def test_brief_install_keeps_existing_text_and_follows_config_dir(tmp_path, monkeypatch):
    from folio_memory import brief_file

    cfg = tmp_path / "profile"
    cfg.mkdir()
    (cfg / "CLAUDE.md").write_text("@~/.claude/CLAUDE.md")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    target, added = brief_file.install("claude-code")
    assert added and target == cfg / "CLAUDE.md"
    assert target.read_text() == f"@~/.claude/CLAUDE.md\n\n{brief_file.INSTALL_NOTE}\n{brief_file.import_line('claude-code')}\n"
    assert brief_file.imported("claude-code")
    # CLAUDE_CONFIG_DIR가 없으면 Claude Code는 ~/.claude/CLAUDE.md만 읽는다 → 거기엔 아직 없음
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert not brief_file.imported("claude-code")
    home_md = tmp_path / "home" / ".claude" / "CLAUDE.md"
    brief_file.install("claude-code", home_md)
    assert brief_file.imported("claude-code")
    # 다른 프로필은 자기 CLAUDE.md만 읽는다: ~/.claude/CLAUDE.md를 안 가져오면 가져온 것이 아니다 (대화에 넣어야 함)
    other = tmp_path / "other"
    other.mkdir()
    (other / "CLAUDE.md").write_text("프로필 지침\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    assert not brief_file.imported("claude-code")
    # 가져오기를 따라가서 닿으면 가져온 것이다 (사용자님 프로필: @~/.claude/CLAUDE.md)
    (other / "CLAUDE.md").write_text("@~/.claude/CLAUDE.md\n")
    assert brief_file.imported("claude-code")
    with pytest.raises(ValueError):
        brief_file.install("antigravity")  # 아직 방법 없음
    with pytest.raises(ValueError):
        brief_file.install("codex")  # AGENTS.md에는 가져오기가 없다


def test_brief_file_kept_when_server_fails_and_old_server_shape():
    from folio_memory import brief_file

    brief_file.write("claude-code", {"shared": "마지막 브리프", "agent": "claude-code", "agent_body": ""})

    class Down(FakeClient):
        def brief(self, agent=None):
            raise OSError("down")

    out = hooks.run("session-start", "claude-code", json.dumps({"session_id": "s1"}), Down())
    assert "마지막 브리프" in out["hookSpecificOutput"]["additionalContext"]  # 읽을 파일이 아직 없으면 마지막 글을 대화에
    assert "마지막 브리프" in brief_file.path("claude-code").read_text()  # 서버가 죽어도 지우지 않는다
    assert brief_file.sections({"USER": "예전 서버", "MEMORY": ""}, "claude-code") == [("USER", "예전 서버")]


def test_brief_still_injected_when_file_cannot_be_written(monkeypatch):
    from folio_memory import brief_file

    def broken(*a, **k):
        raise PermissionError("read-only")

    monkeypatch.setattr(brief_file, "_replace", broken)
    out = hooks.run("session-start", "claude-code", json.dumps({"session_id": "s1"}), FakeClient())
    assert "사용자님" in out["hookSpecificOutput"]["additionalContext"]


# ── stdio MCP 다리 ──
def test_mcp_stdio():
    class C:
        config = Config("http://x", "k")  # server_url 없음: 우편함 도구는 목록에만 있고 부르면 설정 안내

        def mcp(self, msg):
            return None if "id" not in msg else {"jsonrpc": "2.0", "id": msg["id"], "result": {"echo": msg["method"]}}

    out = io.StringIO()
    mcp_stdio.serve(
        io.StringIO('{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n{"jsonrpc":"2.0","method":"notifications/initialized"}\nnot-json\n'),
        out,
        C(),
    )
    got = [json.loads(ln) for ln in out.getvalue().splitlines()]
    assert got[0]["result"]["echo"] == "tools/list" and got[1]["error"]["code"] == -32700 and len(got) == 2
