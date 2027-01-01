import io
import json
import os
import subprocess
import sys
from datetime import date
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


def test_parse_claude_skips_the_summary_written_when_a_conversation_is_compacted(tmp_path):
    """대화를 줄일 때 Claude Code가 쓰는 요약문은 이미 올라간 대화를 다시 적은 글이다. 사람 말로도 자동 글로도 올리지 않는다."""
    rows = [
        {"type": "user", "uuid": "u1", "message": {"content": "배포 순서를 정하자"}},
        {
            "type": "user",
            "uuid": "u2",
            "isCompactSummary": True,
            "message": {"content": "This session is being continued…\n배포 순서는 A였다가 B로 바뀌었다"},
        },
        {"type": "assistant", "uuid": "a1", "message": {"content": [{"type": "text", "text": "B 순서로 이어 갑니다."}]}},
    ]
    f = tmp_path / "t.jsonl"
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    lines, _ = transcripts.parse_claude(str(f))
    assert [ln["uuid"] for ln in lines] == ["u1", "a1"]


def test_parse_antigravity_ignores_partial_line():
    lines, end = transcripts.parse_antigravity(str(FX / "antigravity.jsonl"))
    assert [(ln["role"], ln["text"]) for ln in lines] == [
        ("user", "운영 배포는 docker compose로 확정"),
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


class DynamicRecallClient(FakeClient):
    def __init__(self, hits: list[Hit]):
        super().__init__()
        self.hits = hits

    def recall(self, query, top_k=5, **kw):
        self.calls.append(("recall", query, kw))
        return list(self.hits)


def _prompt(session_id: str = "s1", text: str = "folio-memory 포트가 몇 번이야?") -> str:
    return json.dumps({"session_id": session_id, "cwd": "/tmp", "prompt": text})


def test_updated_page_is_reinjected_in_open_session():
    v1 = Hit("page:1", "포트는 8891", 0.9, "page", "work/folio-memory", "t", "2026-12-20T00:00:00+00:00", 3, "folio", "personal", False)
    c = DynamicRecallClient([v1])
    out = hooks.run("user-prompt", "claude-code", _prompt(), c)
    assert "포트는 8891" in out["hookSpecificOutput"]["additionalContext"]

    # 점수와 age_days가 달라져도 같은 판·같은 글이면 다시 넣지 않는다
    c.hits = [
        Hit("page:1", "포트는 8891", 0.72, "page", "work/folio-memory", "t", "2026-12-20T00:00:00+00:00", 4, "folio", "personal", False)
    ]
    assert hooks.run("user-prompt", "claude-code", _prompt(), c) == {}

    # 드림이 페이지를 고치면(내용·갱신 시각 변경) 같은 세션에서도 다시 넣는다
    v2 = Hit("page:1", "포트는 8892", 0.9, "page", "work/folio-memory", "t", "2026-12-21T01:00:00+00:00", 0, "folio", "personal", False)
    c.hits = [v2]
    out2 = hooks.run("user-prompt", "claude-code", _prompt(), c)
    assert "포트는 8892" in out2["hookSpecificOutput"]["additionalContext"]
    assert hooks.run("user-prompt", "claude-code", _prompt(), c) == {}

    # 같은 조각 글이라도 페이지 갱신 시각이 바뀌면 다시 넣는다
    v3 = Hit("page:1", "포트는 8892", 0.9, "page", "work/folio-memory", "t", "2026-12-22T00:00:00+00:00", 0, "folio", "personal", False)
    c.hits = [v3]
    assert "포트는 8892" in hooks.run("user-prompt", "claude-code", _prompt(), c)["hookSpecificOutput"]["additionalContext"]

    # 같은 페이지의 다른 조각이 맞으면 새로 넣고, 앞서 넣은 조각으로 돌아가도 번갈아 반복하지 않는다
    other_chunk = Hit(
        "page:1",
        "롤백은 이전 태그로 한다",
        0.88,
        "page",
        "work/folio-memory",
        "t",
        "2026-12-22T00:00:00+00:00",
        0,
        "folio",
        "personal",
        False,
    )
    c.hits = [other_chunk]
    assert "롤백은 이전 태그로 한다" in hooks.run("user-prompt", "claude-code", _prompt(), c)["hookSpecificOutput"]["additionalContext"]
    c.hits = [v3]
    assert hooks.run("user-prompt", "claude-code", _prompt(), c) == {}


def test_updated_hit_without_date_uses_content_fingerprint():
    """옛 서버처럼 date가 비어 있어도 글이 바뀌면 다시 넣고, 그대로면 건너뛴다."""
    h1 = Hit("page:1", "포트는 8891", 0.9, "page", "work/folio-memory", "t", None, None, "folio", "personal", False)
    c = DynamicRecallClient([h1])
    assert "포트는 8891" in hooks.run("user-prompt", "claude-code", _prompt(), c)["hookSpecificOutput"]["additionalContext"]
    assert hooks.run("user-prompt", "claude-code", _prompt(), c) == {}

    h2 = Hit("page:1", "포트는 8892", 0.9, "page", "work/folio-memory", "t", None, None, "folio", "personal", False)
    c.hits = [h2]
    assert "포트는 8892" in hooks.run("user-prompt", "claude-code", _prompt(), c)["hookSpecificOutput"]["additionalContext"]
    assert hooks.run("user-prompt", "claude-code", _prompt(), c) == {}


def test_evidence_update_reinjects_page_without_spurious_repeats():
    base = {**PAGE_HIT}
    c = DynamicRecallClient([Hit.from_json({**base, "evidence": [EVIDENCE[0]]})])
    out = hooks.run("user-prompt", "claude-code", _prompt(), c)
    assert "47초로 바꿨다" in out["hookSpecificOutput"]["additionalContext"]
    assert hooks.run("user-prompt", "claude-code", _prompt(), c) == {}

    # 같은 페이지에 근거가 비어서 오면 이미 본 본문이므로 다시 넣지 않는다
    c.hits = [Hit.from_json({**base, "evidence": []})]
    assert hooks.run("user-prompt", "claude-code", _prompt(), c) == {}

    # 새 근거 노트가 붙으면 다시 넣고, 순서만 바뀐 같은 근거는 건너뛴다
    c.hits = [Hit.from_json({**base, "evidence": [EVIDENCE[0], EVIDENCE[1]]})]
    out2 = hooks.run("user-prompt", "claude-code", _prompt(), c)
    assert "3번까지" in out2["hookSpecificOutput"]["additionalContext"]
    c.hits = [Hit.from_json({**base, "evidence": [EVIDENCE[1], EVIDENCE[0]]})]
    assert hooks.run("user-prompt", "claude-code", _prompt(), c) == {}

    # 근거 노트 내용이 바뀌면 다시 넣는다
    edited = {**EVIDENCE[1], "text": "결제 재시도는 5번까지"}
    c.hits = [Hit.from_json({**base, "evidence": [edited]})]
    assert "5번까지" in hooks.run("user-prompt", "claude-code", _prompt(), c)["hookSpecificOutput"]["additionalContext"]


def test_legacy_injected_state_and_500_item_bound():
    """옛 세션 상태(["page:1"])도 오류 없이 읽고, 지문 키로 갈아 끼우며 500개 한도를 지킨다."""
    hooks.save_state("claude-code", "s-legacy", {"injected": ["page:1", "episode:2"]})
    h1 = Hit.from_json(PAGE_HIT)
    c = DynamicRecallClient([h1])
    out = hooks.run("user-prompt", "claude-code", _prompt("s-legacy"), c)
    assert "결제 타임아웃" in out["hookSpecificOutput"]["additionalContext"]
    saved = hooks.load_state("claude-code", "s-legacy")["injected"]
    assert "page:1" not in saved and "episode:2" in saved
    assert any(k.startswith("page:1#") for k in saved)
    assert hooks.run("user-prompt", "claude-code", _prompt("s-legacy"), c) == {}

    c.hits = [Hit.from_json({**PAGE_HIT, "text": "결제 타임아웃은 60초", "date": "2026-12-21T00:00:00+00:00"})]
    assert "60초" in hooks.run("user-prompt", "claude-code", _prompt("s-legacy"), c)["hookSpecificOutput"]["additionalContext"]

    # 500개 한도: 가장 오래된 항목이 빠지고 방금 넣은 항목이 남는다
    hooks.save_state("claude-code", "s-cap", {"injected": [f"page:{i}#old" for i in range(hooks.MAX_INJECTED)]})
    c.hits = [Hit.from_json({**PAGE_HIT, "id": "page:999"})]
    assert hooks.run("user-prompt", "claude-code", _prompt("s-cap"), c)
    capped = hooks.load_state("claude-code", "s-cap")["injected"]
    assert len(capped) == hooks.MAX_INJECTED
    assert "page:0#old" not in capped and capped[-1].startswith("page:999#")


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


# ── 넣는 자리와 양: 사람이 친 말에만, 기준 점수 이상 3개까지, 기억 하나는 800자까지 ──
TASK_NOTICE = "<task-notification>\n<task-id>b1</task-id>\n<summary>Background command finished</summary>\n</task-notification>"
PEER_MESSAGE = (
    '<cross-session-message from="uds:/tmp/x.sock" from-name="다른 세션">\n배포가 끝났는지 확인해 주세요\n</cross-session-message>'
)


@pytest.mark.parametrize(
    "text",
    [
        TASK_NOTICE,
        TASK_NOTICE + "\n<system-reminder>\nStop hook feedback: 새 편지가 왔습니다\n</system-reminder>",
        PEER_MESSAGE,
        "Another Claude session sent a message:\n" + PEER_MESSAGE + "\n\nThis came from another Claude session — not typed by your user.",
        '<teammate-message teammate_id="worker-1">\n맡은 일을 끝냈습니다. 결과를 봐 주세요\n</teammate-message>',
    ],
)
def test_machine_made_text_is_not_searched(text):
    """작업 알림과 다른 세션의 메시지는 사람이 친 말이 아니다. 기억을 찾지 않는다."""
    c = FakeClient()
    assert hooks.run("user-prompt", "claude-code", _prompt(text=text), c) == {}
    assert c.calls == []


@pytest.mark.parametrize(
    "text",
    [
        '<channel source="voice">\nfolio-memory 포트가 몇 번이야?\n</channel>',  # 음성으로 한 말도 사람의 말이다
        "아까 온 <task-notification> 알림은 왜 이렇게 잦아?",  # 알림 이야기를 하는 사람의 말
        "<details>\n로그를 붙인다\n</details>\n이거 왜 실패했어?",
    ],
)
def test_human_text_with_tags_is_still_searched(text):
    c = FakeClient()
    out = hooks.run("user-prompt", "claude-code", _prompt(text=text), c)
    assert "포트는 8891" in out["hookSpecificOutput"]["additionalContext"]


def _scored(n: int, score: float) -> dict:
    return {**PAGE_HIT, "id": f"page:{n}", "text": f"기억 {n}번", "score": score, "score_kind": "rerank"}


def test_only_memories_over_the_score_floor_go_in_up_to_three(monkeypatch):
    """훅은 0.7 이상인 기억을 3개까지만 청한다. 0.7 아래와 네 번째부터는 들어가지 않는다."""
    found = [_scored(n, score) for n, score in enumerate([0.95, 0.9, 0.8, 0.75, 0.6], start=1)]
    client, asked = MemoryClient(config=Config(url="http://x", api_key="k", profile=None, timeout=1)), []

    def server(method, path, body=None, **kw):  # 서버가 하는 대로: 기준 아래를 빼고 청한 개수만 준다
        asked.append(body)
        return {"results": [h for h in found if h["score"] >= body["min_score"]][: body["top_k"]]}

    monkeypatch.setattr(client, "request", server)
    ask = {"prompt": "결제 타임아웃이 몇 초였지?", "subagent": False, "first_invocation": True, "session_id": "s-floor", "cwd": ""}
    context = hooks.on_user_prompt(client, "claude-code", ask)
    assert (asked[0]["min_score"], asked[0]["top_k"]) == (0.7, 3)
    assert [n for n in range(1, 6) if f"기억 {n}번" in context] == [1, 2, 3]

    # 기준을 0.7로만 올린 서버가 넷을 줘도(개수를 지키지 않아도) 앞의 셋만 넣는다
    monkeypatch.setattr(client, "request", lambda *a, **k: {"results": found[:4]})
    context = hooks.on_user_prompt(client, "claude-code", {**ask, "session_id": "s-cap3"})
    assert [n for n in range(1, 6) if f"기억 {n}번" in context] == [1, 2, 3]

    # 기준을 넘는 기억이 없으면 아무것도 넣지 않는다
    found[:] = [_scored(9, 0.69)]
    monkeypatch.setattr(client, "request", server)
    assert hooks.on_user_prompt(client, "claude-code", {**ask, "session_id": "s-none"}) is None


def _memory_blocks(context: str) -> str:
    return "\n".join(context.split("\n")[2:-1])  # 꼬리표와 안내 줄을 뺀, 기억이 적힌 줄들


def _page_rows(days: range) -> list[str]:
    """페이지 본문처럼 오래된 줄이 위에 있는 줄들. 줄마다 12월의 그 날짜가 적혀 있다."""
    return [f"- {d}일에 정한 것: " + "가" * 50 + f" (2026-12-{d:02d} 기준)" for d in days]


@pytest.fixture
def on_dec_30(monkeypatch):
    monkeypatch.setattr(hooks, "_today", lambda: date(2026, 12, 30))


def test_a_long_page_memory_keeps_its_summary_evidence_and_newest_lines(on_dec_30):
    """800자를 넘는 페이지 기억은 제목·요약과 가장 잘 맞은 근거 노트를 남기고, 본문은 날짜가 새 줄부터 담는다. 남은 줄은 페이지에 적힌 순서 그대로다."""
    rows = _page_rows(range(1, 21))  # 1,600자쯤
    hit = Hit.from_json({**PAGE_HIT, "text": "[work/pay] 결제\n결제 설정을 다룬다\n\n" + "\n".join(rows), "evidence": EVIDENCE[:1]})
    head, summary, blank, *shown, note, mark = _memory_blocks(hooks.format_hits([hit])).split("\n")
    assert (head, summary, blank) == ("- [work/pay · 10일 전 · shop] [work/pay] 결제", "결제 설정을 다룬다", "")
    assert [note] == hit.evidence_lines()
    assert 3 <= len(shown) < 20 and shown == rows[-len(shown) :]  # 가장 새 줄들이, 페이지 순서대로
    assert mark == hooks.ROWS_CUT_MARK.format(n=20 - len(shown))
    assert 700 < len("\n".join([head, summary, blank, *shown, note, mark])) <= 800


def test_the_newest_lines_are_kept_wherever_they_sit_in_the_page(on_dec_30):
    rows = _page_rows(range(1, 21))
    mixed = rows[10:] + rows[:10]  # 새 줄이 위쪽에 있는 페이지
    block = _memory_blocks(hooks.format_hits([Hit.from_json({**PAGE_HIT, "text": "결제\n\n" + "\n".join(mixed)})]))
    shown = [r for r in block.split("\n") if r in rows]
    assert rows[-1] in shown and rows[0] not in shown and shown == [r for r in mixed if r in shown]


def test_a_page_memory_is_dated_by_its_newest_line_not_by_the_last_edit(on_dec_30):
    """머리의 날짜는 보이는 줄의 날짜다. 페이지를 어제 고쳤어도 꺼낸 줄이 한 달 전 것이면 한 달 전이라고 적는다."""
    old = {**PAGE_HIT, "age_days": 1, "text": "결제\n\n- 타임아웃은 30초 (2026-11-30 기준)\n- 재시도는 3번 (2026-11-20 기준)"}
    assert _memory_blocks(hooks.format_hits([Hit.from_json(old)])).startswith("- [work/pay · 30일 전 · shop] 결제")
    today = {**old, "text": "결제\n\n- 타임아웃은 47초 (2026-12-30 기준)\n- 2027-03-01에 다시 본다"}  # 앞날은 세지 않는다
    assert _memory_blocks(hooks.format_hits([Hit.from_json(today)])).startswith("- [work/pay · 오늘 · shop] 결제")
    undated = {**old, "text": "결제\n\n- 결제는 카드만 받는다"}  # 날짜가 없는 줄뿐이면 전처럼 페이지를 고친 날
    assert _memory_blocks(hooks.format_hits([Hit.from_json(undated)])).startswith("- [work/pay · 1일 전 · shop] 결제")
    note = {**old, "source_type": "episode", "page": None, "age_days": 4}  # 노트의 날짜는 그 노트를 적은 날 그대로
    assert _memory_blocks(hooks.format_hits([Hit.from_json(note)])).startswith("- [기록 · 4일 전 · shop] 결제")


def test_evidence_counts_toward_the_800_chars():
    """근거 노트도 800자 안에서 센다. 가장 잘 맞은 노트를 먼저 담고, 둘째 노트는 본문 줄을 담고도 자리가 남을 때 담는다."""
    notes = [{"id": f"episode:{n}", "text": f"{n}번 노트 " + "다" * 84, "date": None} for n in (1, 2)]

    def block_of(rows: list[str]) -> str:
        return _memory_blocks(hooks.format_hits([Hit.from_json({**PAGE_HIT, "text": "결제\n\n" + "\n".join(rows), "evidence": notes})]))

    many = block_of(["- " + "나" * 68 for _ in range(10)])  # 본문만으로는 800자가 안 되지만 노트까지는 넘친다
    assert len(many) <= 800 and "1번 노트" in many and "2번 노트" not in many
    assert many.count("- " + "나" * 68) == 9 and many.endswith(hooks.ROWS_CUT_MARK.format(n=2))  # 줄 하나와 둘째 노트가 빠졌다
    few = block_of(["- " + "라" * 248 for _ in range(3)])  # 긴 줄 둘을 담고 남은 자리에 셋째 줄은 안 들어가지만 둘째 노트는 들어간다
    assert len(few) <= 800 and "1번 노트" in few and "2번 노트" in few
    assert few.count("- " + "라" * 248) == 2 and few.endswith(hooks.ROWS_CUT_MARK.format(n=1))


def test_one_very_long_line_is_cut_at_the_limit_and_short_memories_are_untouched():
    long_line = Hit.from_json({**PAGE_HIT, "text": "라" * 2000})
    block = _memory_blocks(hooks.format_hits([long_line]))
    assert len(block) == 800 and block.startswith("- [work/pay · 3일 전 · shop] 라라라") and block.endswith(hooks.CUT_MARK)
    short = Hit.from_json({**PAGE_HIT, "evidence": EVIDENCE})
    assert "… (길어서" not in hooks.format_hits([short])


def test_a_long_note_is_cut_from_the_front_on_a_line_end():
    """노트는 줄마다 날짜가 있는 글이 아니다. 앞에서부터 남기고 줄 끝에서 끊는다."""
    text = "\n".join(f"{n}번째 줄: " + "마" * 60 for n in range(1, 31))
    note = Hit.from_json({**PAGE_HIT, "source_type": "episode", "page": None, "text": text})
    *kept, mark = _memory_blocks(hooks.format_hits([note])).split("\n")
    whole = ["- [기록 · 3일 전 · shop] " + text.split("\n")[0], *text.split("\n")[1:]]
    assert mark == hooks.CUT_MARK and kept == whole[: len(kept)] and 700 < len("\n".join([*kept, mark])) <= 800


def test_injection_limits_come_from_the_environment():
    """0.7 · 3개 · 800자는 처음 값이고, 환경 변수로 바꾼다."""
    code = "from folio_memory import hooks; print(hooks.MIN_SCORE, hooks.TOP_K, hooks.MAX_CHARS)"

    def read(**env: str) -> list[str]:
        clean = {k: v for k, v in os.environ.items() if not k.startswith("FOLIO_MEMORY_")}
        return subprocess.run([sys.executable, "-c", code], env={**clean, **env}, capture_output=True, text=True, check=True).stdout.split()

    assert read() == ["0.7", "3", "800"]
    assert read(FOLIO_MEMORY_MIN_SCORE="0.6", FOLIO_MEMORY_TOP_K="5", FOLIO_MEMORY_MAX_CHARS="1200") == ["0.6", "5", "1200"]


# ── 브리프 파일 (유저 CLAUDE.md가 가져오기) ──
def test_session_start_writes_brief_file_and_the_import_reads_it(tmp_path):
    from folio_memory import brief_file

    c = FakeClient()
    assert hooks.run("session-start", "claude-code", json.dumps({"session_id": "s1", "source": "startup"}), c) == {}
    assert ("brief", "claude-code") in c.calls
    text = brief_file.path("claude-code").read_text()
    assert text.startswith(brief_file.HEADER) and "# claude-code 전용\ncontext7로 문서를 찾는다." in text

    (tmp_path / "home" / ".claude" / "CLAUDE.md").write_text(f"@{brief_file.path('claude-code')}\n")
    # 가져오게 된 뒤: 파일만 새로 쓰고 대화에는 안 넣는다 (CLAUDE.md로 들어가니까)
    assert hooks.run("session-start", "claude-code", json.dumps({"session_id": "s2", "source": "startup"}), c) == {}


def test_session_start_uses_the_tokens_agent_scope():
    """칸은 서버가 정한 에이전트로 정해진다: laptop이라고 답하면 laptop 칸. 에이전트 칸엔 직접 관리 안내가 붙는다."""
    from folio_memory import brief_file

    class DeviceClient(FakeClient):
        def brief(self, agent=None):
            self.calls.append(("brief", agent))
            return {
                "shared": "사용자님.",
                "agent": agent or "laptop",
                "agent_body": "" if agent else "작업 폴더는 ~/work",
                "agent_version": 1,
            }

    c = DeviceClient()
    hooks.run("session-start", "claude-code", json.dumps({"session_id": "d1", "source": "startup"}), c)
    assert c.calls == [("brief", None)]  # 토큰에 이름이 있으면 플러그인 이름으로 다시 묻지 않는다
    text = brief_file.path("claude-code").read_text()
    assert "# laptop 전용\n작업 폴더는 ~/work\n\n" + brief_file.OWN_NOTE in text
    empty = brief_file.sections({"shared": "", "agent": "home-server", "agent_body": ""}, "claude-code")
    assert empty == [("home-server 전용", "(비어 있음)\n\n" + brief_file.OWN_NOTE)]  # 비어 있어도 채울 수 있게 안내
    assert brief_file.sections({"shared": "공용만", "agent": None, "agent_body": ""}, "claude-code") == [
        ("공용", f"{brief_file.NOTICE}\n\n공용만")
    ]


def test_import_is_looked_up_where_this_claude_reads(tmp_path, monkeypatch):
    from folio_memory import brief_file

    cfg = tmp_path / "profile"
    cfg.mkdir()
    line = f"@{brief_file.path('claude-code')}\n"
    (cfg / "CLAUDE.md").write_text("@~/.claude/CLAUDE.md\n\n" + line)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    assert brief_file.imported("claude-code")
    # CLAUDE_CONFIG_DIR가 없으면 Claude Code는 ~/.claude/CLAUDE.md만 읽는다 → 거기엔 아직 없음
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert not brief_file.imported("claude-code")
    home_md = tmp_path / "home" / ".claude" / "CLAUDE.md"
    home_md.parent.mkdir(parents=True)
    home_md.write_text(line)
    assert brief_file.imported("claude-code")
    # 다른 프로필은 자기 CLAUDE.md만 읽는다: ~/.claude/CLAUDE.md를 안 가져오면 가져온 것이 아니다 (대화에 넣어야 함)
    other = tmp_path / "other"
    other.mkdir()
    (other / "CLAUDE.md").write_text("프로필 지침\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    assert not brief_file.imported("claude-code")
    # 가져오기를 따라가서 닿으면 가져온 것이다 (@~/.claude/CLAUDE.md)
    (other / "CLAUDE.md").write_text("@~/.claude/CLAUDE.md\n")
    assert brief_file.imported("claude-code")


def test_brief_file_kept_when_server_fails():
    from folio_memory import brief_file

    brief_file.write("claude-code", {"shared": "마지막 브리프", "agent": "claude-code", "agent_body": ""})

    class Down(FakeClient):
        def brief(self, agent=None):
            raise OSError("down")

    out = hooks.run("session-start", "claude-code", json.dumps({"session_id": "s1"}), Down())
    assert "마지막 브리프" in out["hookSpecificOutput"]["additionalContext"]  # 읽을 파일이 아직 없으면 마지막 글을 대화에
    assert "마지막 브리프" in brief_file.path("claude-code").read_text()  # 서버가 죽어도 지우지 않는다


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
