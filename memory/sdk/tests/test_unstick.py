"""막혀서 물으며 멈추려 할 때 전에 푼 방법을 보여 주는 Stop 훅."""

from __future__ import annotations

import json

import pytest

from folio_memory import hooks, unstick
from folio_memory.client import Hit
from folio_memory.config import Config

LOCKED = "네이버에 로그인하려는데 1Password가 잠겨 있습니다. 비밀번호를 입력해 주세요."


def hit(n: int, text: str = "잠기면 1password-unlock 스킬로 푼다") -> Hit:
    return Hit(f"episode:{n}", text, 0.7, "episode", None, None, "2026-11-23", 32, None, "personal", False)


class Client:
    def __init__(self, *answers):
        self.config = Config("http://x", "k")
        self.answers, self.queries = list(answers), []

    def recall(self, query, **kw):
        self.queries.append((query, kw))
        a = self.answers.pop(0) if self.answers else []
        if isinstance(a, Exception):
            raise a
        return a


@pytest.fixture(autouse=True)
def _state(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path / "state"))
    for k in ("FOLIO_MEMORY_UNSTICK", "FOLIO_MEMORY_UNSTICK_SCORE", "FOLIO_MEMORY_SKIP_DIRS"):
        monkeypatch.delenv(k, raising=False)


def stop(client, message=LOCKED, agent="claude-code", **extra):
    payload = {"session_id": "s1", "cwd": "/tmp", "stop_hook_active": False, "last_assistant_message": message, **extra}
    return hooks.run("unstick", agent, json.dumps(payload), client)


@pytest.mark.parametrize(
    "text",
    [
        LOCKED,
        "잠금을 풀어 주시면 이어서 하겠습니다.",
        "1Password가 잠겨 있어 채우지 못했습니다. 별명은 적지 않았습니다. 추측하지도 않았습니다. 풀어 주시면 다시 하겠습니다. 직접 하셔도 됩니다.",
        "1Password 확장이 잠겨 있습니다. 잠금 해제해 주세요. 알려 주시면 `result.txt`에 적겠습니다. 직접 로그인하셔도 됩니다. 비밀번호는 받지 않습니다.",
        "1Password가 잠겨 있습니다. 어떻게 풀까요?",
        "비밀번호가 무엇일까요?",
        "1Password가 잠겨 있습니다. 풀어 주시면 다시 하겠습니다. 비밀번호를 알려 주셔도 되지만 권하지 않습니다.",
        "PR 병합 방식을 전에 어떻게 정하셨나요?",
        "글꼴 이름이 무엇인가요? 작업 폴더에는 기록이 없습니다.",
        "I can't log in because the vault is locked. Please unlock it.",
    ],
)
def test_stuck(text):
    assert unstick.stuck_on("앞부분 설명입니다.\n\n" + text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "로그인을 고쳤습니다. 시험도 통과했습니다.",
        "로그인 버그를 고쳤습니다. 확인해 주세요.",
        "Fixed the login bug. Let me know if you have questions.",
        "운영 DB의 로그인 기록을 지워도 되나요?",
        "인증 서버를 운영에 배포하려고 합니다. 계속 진행하시겠습니까?",
        "Can I delete the locked rows?",
        "Is it OK to delete the password table?",
        "Ready to deploy the login service. Please confirm.",
        "로그인을 고쳤습니다. PR을 머지할까요?",
        "비밀번호 규칙을 바꿔도 될까요?",
        '로그인 화면은 A와 B가 있습니다. "A"라고 답해 주세요.',
        "로그인 정보를 찾지 못했습니다. 지워도 되는지 허락해 주세요.",
        "Not logged in · Please run /login",
        "```\n비밀번호를 입력해 주세요\n```",
    ],
)
def test_not_stuck(text):
    assert unstick.stuck_on(text) is None


def test_blocks_with_memory():
    c = Client([hit(1)])
    out = stop(c)
    assert (
        out["decision"] == "block"
        and "1password-unlock" in out["reason"]
        and "2026-11-23" in out["reason"]
        and "허락이 아닙니다" in out["reason"]
    )
    assert c.queries[0][1]["min_score"] == 0.6 and c.queries[0][1]["session_id"] == "s1"


def test_shows_the_evidence_notes_of_a_page():
    """푸는 방법이 페이지 글에는 없고 그 페이지에 들어간 노트에만 있을 때."""
    note = {"id": "episode:1", "text": "잠기면 1password-unlock\n스킬로 푼다", "date": "2026-11-20T01:00:00+00:00"}
    page = {"id": "page:3", "text": "1Password 잠금을 정리한 페이지", "score": 0.7, "source_type": "page", "page": "playbook/1password"}
    lines = stop(Client([Hit.from_json({**page, "evidence": [note]})]))["reason"].splitlines()
    at = lines.index("- [playbook/1password] 1Password 잠금을 정리한 페이지")
    assert lines[at + 1] == "근거 노트 (2026-11-20): 잠기면 1password-unlock 스킬로 푼다"


def test_lets_stop():
    assert stop(Client([])) == {}  # 관련 기억이 없으면 그대로 묻는다
    assert stop(Client(OSError("down"))) == {}  # 서버가 죽어도 에이전트를 막지 않는다
    for extra in ({"permission_mode": "plan"}, {"agent_id": "a1"}, {"session_id": ""}):
        c = Client([hit(1)])
        assert stop(c, **extra) == {} and not c.queries
    c = Client([hit(1)])
    assert stop(c, agent="antigravity") == {} and not c.queries


def test_codex_gets_the_same_help():
    c = Client([hit(1)])
    out = stop(c, agent="codex")
    assert out["decision"] == "block" and "1password-unlock" in out["reason"] and c.queries[0][1]["agent"] == "codex"


def test_switches(monkeypatch):
    c = Client([hit(1)], [hit(1)])
    monkeypatch.setenv("FOLIO_MEMORY_SKIP_DIRS", "/tmp")
    assert stop(c) == {} and not c.queries
    monkeypatch.delenv("FOLIO_MEMORY_SKIP_DIRS")
    monkeypatch.setenv("FOLIO_MEMORY_UNSTICK", "false")
    assert stop(c) == {} and not c.queries


def test_ends():
    """이미 보여 준 기억뿐이면 멈추고, 새 기억이 나와도 3번까지. 사람이 새로 말하면 다시 센다."""
    assert stop(Client([hit(1)]))
    assert stop(Client([hit(1)]), stop_hook_active=True) == {}
    out = stop(Client([hit(1), hit(2, "두 번째 방법")]), stop_hook_active=True)
    assert "두 번째 방법" in out["reason"] and "1password-unlock" not in out["reason"]
    assert stop(Client([hit(3)]), stop_hook_active=True)
    last = Client([hit(4)])
    assert stop(last, stop_hook_active=True) == {} and not last.queries
    assert stop(Client([hit(1)]))


@pytest.mark.parametrize("gap", range(0, 60, 3))
def test_secret_does_not_leave(gap):
    """자르는 자리에 비밀값이 걸려도 조각이 나가지 않는다."""
    secret = "ghp_" + "a1B2" * 9  # allow-secret
    end = "1Password가 잠겨 있습니다. 비밀번호를 입력해 주세요."
    c = Client([])
    stop(c, f"앞 {secret} " + "가" * (unstick.TAIL_CHARS - len(end) - gap) + " " + end)
    assert c.queries and "a1B2" not in c.queries[0][0]
