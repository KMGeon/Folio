"""우편함 버전 동기화 (release.py): 원하는 판 읽기, 고정 명령 업데이트, 한 번만 띄우기, 보고, 세션 시작 훅, 지켜보기."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest
from fake_folio import KEY, ME, FakeFolio

from folio_memory import hooks, inbox_watch, release
from folio_memory._version import __version__
from folio_memory.client import MemoryClient
from folio_memory.config import Config, memory_url_of
from folio_memory.inbox import InboxClient
from folio_memory.inbox_watch import WatchSettings

NEWER = "9.9.9"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_MEMORY_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("FOLIO_MEMORY_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # 세션 시작 훅이 진짜 ~/.claude/rules에 쓰지 않게
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    for name in ("FOLIO_MEMORY_URL", "FOLIO_MEMORY_API_KEY", "FOLIO_MEMORY_SERVER_URL", "CLAUDE_CODE_ENTRYPOINT"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def folio():
    f = FakeFolio()
    yield f
    f.close()


@pytest.fixture
def cfg(folio) -> Config:
    return Config(url=memory_url_of(folio.url), api_key=KEY, timeout=5, server_url=folio.url)


def _want(folio, version: str, at: str = "2026-12-21T08:00:00+00:00") -> None:
    folio.release = {"plugin_version": version, "handoff_version": 1, "released_at": at}


def _reports(folio) -> int:
    return sum(1 for m, p in folio.calls if (m, p) == ("PUT", "/mcp/inbox/me"))


class QuickBrief(MemoryClient):
    def brief(self):  # 기억 서버는 이 시험의 관심이 아니다
        return {"USER": "", "MEMORY": ""}


def _session_start(cfg, spawned: list[str], monkeypatch, agent: str = "claude-code") -> dict:
    monkeypatch.setattr(release, "spawn_apply", spawned.append)
    return hooks.run("session-start", agent, json.dumps({"session_id": "s1", "source": "startup"}), QuickBrief(config=cfg))


# ── 세션 시작 훅 (AC-4) ──
def test_session_start_reports_without_spawn_when_same(folio, cfg, monkeypatch):
    _want(folio, __version__)
    spawned: list[str] = []
    _session_start(cfg, spawned, monkeypatch)
    assert spawned == []
    assert _reports(folio) == 1
    assert folio.profiles[ME] == {"version": __version__, "check_ok": True, "check_detail": release.OK_DETAIL}


def test_session_start_spawns_once_when_differs(folio, cfg, monkeypatch):
    _want(folio, NEWER)
    spawned: list[str] = []
    _session_start(cfg, spawned, monkeypatch)
    _session_start(cfg, spawned, monkeypatch)  # 같은 (판, released_at) 이면 다시 띄우지 않는다
    assert spawned == [NEWER]
    assert _reports(folio) == 2  # 보고는 세션마다
    assert folio.profiles[ME]["version"] == __version__ and folio.profiles[ME]["check_ok"] is True


@pytest.mark.parametrize("agent", ["antigravity", "codex"])
def test_session_start_others_report_but_never_update(agent, folio, cfg, monkeypatch):
    _want(folio, NEWER)
    spawned: list[str] = []
    _session_start(cfg, spawned, monkeypatch, agent=agent)
    assert spawned == [] and _reports(folio) == 1
    assert "손으로 업데이트" in folio.profiles[ME]["check_detail"]


def test_session_start_without_release_reports_only(folio, cfg, monkeypatch):
    spawned: list[str] = []
    _session_start(cfg, spawned, monkeypatch)
    assert spawned == [] and folio.profiles[ME]["check_ok"] is True


def test_session_start_slow_server_finishes_in_time(folio, cfg, monkeypatch):
    """server 가 3초씩 늦어도 훅은 5초 한도 안에 끝나고, 아무것도 띄우지 않는다."""
    _want(folio, NEWER)
    folio.delay = 3.0
    spawned: list[str] = []
    started = time.monotonic()
    out = _session_start(cfg, spawned, monkeypatch)
    assert time.monotonic() - started < 4.5
    assert spawned == [] and isinstance(out, dict)


def test_session_start_quiet_when_server_down(cfg, monkeypatch):
    dead = Config(url=cfg.url, api_key=KEY, timeout=5, server_url="http://127.0.0.1:9")
    spawned: list[str] = []
    started = time.monotonic()
    _session_start(dead, spawned, monkeypatch)
    assert time.monotonic() - started < 4.5 and spawned == []


# ── tick: 한 번만, 다시 시도, 끼워 넣기 (R-2·R-4) ──
def test_tick_once_concurrent(folio, cfg):
    _want(folio, NEWER)
    spawned: list[str] = []
    lock = threading.Lock()

    def spawn(target: str) -> None:
        with lock:
            spawned.append(target)

    start = threading.Barrier(8)

    def one() -> None:
        start.wait()
        release.tick(InboxClient(cfg), "claude-code", spawn=spawn)

    threads = [threading.Thread(target=one) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert spawned == [NEWER]


def test_tick_spawns_again_on_new_released_at(folio, cfg):
    spawned: list[str] = []
    _want(folio, NEWER, at="2026-12-21T08:00:00+00:00")
    release.tick(InboxClient(cfg), "claude-code", spawn=spawned.append)
    release.tick(InboxClient(cfg), "claude-code", spawn=spawned.append)
    _want(folio, NEWER, at="2026-12-21T09:00:00+00:00")  # 버튼을 다시 눌렀다
    release.tick(InboxClient(cfg), "claude-code", spawn=spawned.append)
    assert spawned == [NEWER, NEWER]


@pytest.mark.parametrize("bad", ["0.4.0; rm -rf ~", "$(touch /tmp/x)", "latest", "0.4", "../0.4.0", 4, None])
def test_tick_rejects_injection(folio, cfg, bad):
    folio.release = {"plugin_version": bad, "handoff_version": 1, "released_at": "2026-12-21T08:00:00+00:00"}
    spawned: list[str] = []
    release.tick(InboxClient(cfg), "claude-code", spawn=spawned.append)
    assert spawned == []
    assert folio.profiles[ME]["version"] == __version__  # 보고는 한다
    # release-apply 도 판 모양이 아니면 명령을 돌리지 않는다.
    assert release.apply(bad if isinstance(bad, str) else "x", run=_must_not_run) == 2


def _must_not_run(*a, **k):
    raise AssertionError("판 모양이 아니면 명령을 돌리지 않는다")


# ── apply: 고정 명령만, 실패 기록 (AC-5) ──
def test_apply_runs_only_fixed_commands_and_records_failure(folio, cfg):
    calls: list[list[str]] = []

    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[:3] == ["claude", "plugin", "update"]:
            fake = "network down token=sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789"  # allow-public: 시험용 가짜 키
            return SimpleNamespace(returncode=1, stdout="", stderr=fake)
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    code = release.apply(NEWER, run=run, inbox=InboxClient(cfg))
    assert code == 1
    assert calls == [list(c) for c in release.UPDATE_COMMANDS]
    assert all(NEWER not in " ".join(c) for c in calls)  # 판 번호는 명령에 끼워 넣지 않는다
    last = release.last_result()
    assert last and last["target"] == NEWER and last["ok"] is False and "sk-ant-api03" not in last["detail"]
    assert folio.profiles[ME]["check_ok"] is False  # 바로 보고

    # 다음 tick 의 보고도 실패를 말한다 (같은 판으로 다시 띄우지는 않는다).
    _want(folio, NEWER)
    release.claim(NEWER, folio.release["released_at"])
    spawned: list[str] = []
    release.tick(InboxClient(cfg), "claude-code", spawn=spawned.append)
    assert spawned == [] and folio.profiles[ME]["check_ok"] is False
    assert folio.profiles[ME]["check_detail"].startswith(f"{NEWER} 업데이트 실패")


def test_apply_success_and_missing_claude(folio, cfg):
    ok = release.apply(NEWER, run=lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="", stderr=""), inbox=InboxClient(cfg))
    assert ok == 0 and release.last_result()["ok"] is True

    def missing(cmd, **kw):
        raise FileNotFoundError(cmd[0])

    assert release.apply(NEWER, run=missing, inbox=InboxClient(cfg)) == 1
    assert release.last_result()["detail"] == "claude 명령을 찾지 못함"

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 300)

    assert release.apply(NEWER, run=slow, inbox=InboxClient(cfg)) == 1


def test_failed_record_ignored_when_version_matches(folio, cfg):
    release._record(__version__, False, "옛 실패")
    _want(folio, __version__)
    release.tick(InboxClient(cfg), "claude-code", spawn=lambda t: None)
    assert folio.profiles[ME]["check_ok"] is True  # 손으로 올려 판이 맞으면 옛 실패는 잊는다


# ── 지켜보기 10분마다 (AC-5) ──
class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.now += s


def test_watch_ticks_every_600s(folio, cfg):
    _want(folio, NEWER)
    clock, spawned, ticks = Clock(), [], []
    inbox = InboxClient(cfg)

    def tick():
        ticks.append(clock.now)
        release.tick(inbox, "claude-code", spawn=spawned.append)

    code, _ = inbox_watch.watch(
        inbox,
        {"session_id": "s1", "cwd": "/tmp"},
        settings=WatchSettings(interval=30, lifetime=1300, desktop=False, skip_dirs=()),
        sleep=clock.sleep,
        clock=clock,
        notify=lambda letters: None,
        parent_pid=lambda: 1,
        release_tick=tick,
    )
    assert code == 0
    assert ticks == [600.0, 1200.0]
    assert spawned == [NEWER]  # 같은 판으로는 두 번 띄우지 않는다
    assert folio.calls.count(("GET", "/mcp/inbox/release")) == 2


def test_watch_survives_a_failing_tick(folio, cfg):
    clock = Clock()

    def boom():
        raise RuntimeError("tick 실패")

    code, _ = inbox_watch.watch(
        InboxClient(cfg),
        {"session_id": "s1", "cwd": "/tmp"},
        settings=WatchSettings(interval=30, lifetime=700, desktop=False, skip_dirs=()),
        sleep=clock.sleep,
        clock=clock,
        notify=lambda letters: None,
        parent_pid=lambda: 1,
        release_tick=boom,
    )
    assert code == 0 and clock.now >= 700


# ── 최종 리뷰에서 나온 것 ──
def test_tick_reports_even_when_release_read_fails(folio, cfg, monkeypatch):
    def broken(self, timeout=None):
        raise release.FolioMemoryError(503, "잠깐 막힘")

    monkeypatch.setattr(InboxClient, "release", broken)
    spawned: list[str] = []
    release.tick(InboxClient(cfg), "claude-code", spawn=spawned.append)
    assert spawned == [] and folio.profiles[ME] == {"version": __version__, "check_ok": True, "check_detail": release.OK_DETAIL}


def test_spawn_failure_frees_the_attempt_and_retry_clears_old_failure(folio, cfg):
    _want(folio, NEWER)

    def cannot(target: str) -> None:
        raise OSError("python 없음")

    release.tick(InboxClient(cfg), "claude-code", spawn=cannot)
    assert folio.profiles[ME]["check_ok"] is False
    spawned: list[str] = []
    release.tick(InboxClient(cfg), "claude-code", spawn=spawned.append)  # 같은 버튼이어도 다시 해 본다
    assert spawned == [NEWER]

    # 옛 실패 기록이 있어도 새로 띄우기에 성공하면 그 보고는 ok
    release._record(NEWER, False, "옛 실패")
    _want(folio, NEWER, at="2026-12-21T10:00:00+00:00")
    release.tick(InboxClient(cfg), "claude-code", spawn=spawned.append)
    assert folio.profiles[ME]["check_ok"] is True and "업데이트 시작" in folio.profiles[ME]["check_detail"]
