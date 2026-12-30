"""우편함 알림 두 갈래 (옛 folio 플러그인 0.3.4와 같은 규칙).

1. 지켜보기 (Claude Code 전용): Stop 훅을 `asyncRewake`로 걸면 답이 끝날 때마다 뒤에서 돈다.
   `interval`초마다 `GET /mcp/inbox`를 보고, 처음 보는 번호의 편지가 오면 알림 문장을 stderr에 쓰고 2로 끝난다.
   Claude Code는 이 문장을 붙여 쉬고 있는 대화를 깨운다. 편지 내용은 넣지 않는다.
   - 한 컴퓨터에서 지켜보는 곳은 에이전트 이름마다 하나: 가장 최근에 답을 마친 세션이 맡고, 앞서 돌던 것은 멈춘다.
   - 사람이 보지 않는 실행(claude -p·Agent SDK = CLAUDE_CODE_ENTRYPOINT=sdk-*, 빼는 폴더 아래 세션)과 하위 에이전트는 맡지 않는다.
   - 편지 번호마다 한 번만 알린다 (같은 이름의 세션이 함께 쓰는 기록). 없으면 깨어난 대화가 답을 마칠 때 같은 편지로 또 깨운다.
   - 볼 때마다 설정을 다시 읽는다: 도중에 에이전트 이름을 바꾸면 새 이름의 우편함을 본다.
   - 연결이 안 되면 간격을 늘려(최대 10배) 다시 보고, 우편함을 쓸 수 없는 답(401·403·404·405·422)이면 끝낸다.
   - 10분마다 우편함의 원하는 판을 다시 읽는다 (release.tick: 다르면 고정 명령으로 업데이트, 편지는 아니다).
2. 질문 때 알림
   - Claude Code·Codex: 안 읽은 편지가 있으면 세션 시작·질문마다 사용자 화면에 한 줄(systemMessage, `unread_status`). 대화에는 넣지 않는다.
   - Antigravity: 화면 줄이 없어 안 읽은 수가 세션이 들은 수보다 늘었을 때 대화에 한 줄을 넣는다.

설정 (환경 변수)
  FOLIO_MEMORY_INBOX_WATCH_SECONDS   확인 간격(초), 기본 30. 0이면 지켜보지 않는다
  FOLIO_MEMORY_INBOX_WATCH_LIFETIME  한 번 지켜보는 최대 시간(초), 기본·최대 21600 (hooks.json timeout 21900보다 짧게)
  FOLIO_MEMORY_INBOX_DESKTOP_NOTICE  false면 macOS 알림 센터에 띄우지 않는다
  FOLIO_MEMORY_INBOX_WATCH_SKIP      지켜보기를 맡지 않을 폴더를 ':'로 이어 적는다 (~/.orca/bots는 늘 빠짐)
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import release
from .config import Config, load_config, reload_config
from .inbox import PULL_LIMIT, InboxClient, InboxNotConfigured, Unread, senders_of, unread_notice, wake_notice
from .state import log, safe_name, state_dir
from .transport import FolioMemoryError

DEFAULT_INTERVAL_SECONDS = 30
MAX_LIFETIME_SECONDS = 6 * 60 * 60  # integrations/claude-code/hooks/hooks.json 의 inbox-watch timeout(21900)보다 짧아야 한다
RELEASE_EVERY = 600  # 원하는 판을 다시 읽는 간격(초): 버튼을 누르면 늦어도 10분 안에 업데이트가 시작된다
MAX_BACKOFF = 10  # 연결 실패 때 간격을 최대 몇 배까지 늘리나
DEFAULT_SKIP_DIRS = ("~/.orca/bots",)  # 사람이 보지 않는 자동 실행이 도는 곳
GIVE_UP_STATUSES = frozenset({401, 403, 404, 405, 422})  # 기다려도 나아지지 않는 답
FALSY = {"0", "false", "no", "off"}


def _env_seconds(name: str, default: int) -> int:
    try:
        return max(int(os.environ.get(name, str(default))), 0)
    except ValueError:
        return default


@dataclass(frozen=True)
class WatchSettings:
    interval: int
    lifetime: int
    desktop: bool
    skip_dirs: tuple[str, ...]

    @classmethod
    def from_env(cls) -> WatchSettings:
        extra = tuple(p.strip() for p in os.environ.get("FOLIO_MEMORY_INBOX_WATCH_SKIP", "").split(":") if p.strip())
        return cls(
            interval=_env_seconds("FOLIO_MEMORY_INBOX_WATCH_SECONDS", DEFAULT_INTERVAL_SECONDS),
            lifetime=min(_env_seconds("FOLIO_MEMORY_INBOX_WATCH_LIFETIME", MAX_LIFETIME_SECONDS), MAX_LIFETIME_SECONDS),
            desktop=os.environ.get("FOLIO_MEMORY_INBOX_DESKTOP_NOTICE", "true").strip().lower() not in FALSY,
            skip_dirs=(*DEFAULT_SKIP_DIRS, *extra),
        )


# ── 이 컴퓨터의 기록 (state_dir/inbox/) ──
def _dir() -> Path:
    d = state_dir() / "inbox"
    d.mkdir(parents=True, exist_ok=True)
    return d


@contextlib.contextmanager
def _locked() -> Iterator[None]:
    """세션 여러 개가 같은 기록을 고칠 때 한 번에 하나만."""
    with (_dir() / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _read(path: Path) -> str:
    try:
        return path.read_text("utf-8").strip()
    except OSError:
        return ""


def _write(path: Path, value: str) -> None:
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    tmp.write_text(value, "utf-8")
    tmp.replace(path)


def _record(kind: str, name: str | None) -> Path:
    """에이전트 이름마다 따로 두는 기록: 이름이 다르면 우편함도 다르다. 이름을 설정하지 않았으면 이름 없는 파일."""
    return _dir() / (f"{kind}-{safe_name(name)}" if name else kind)


def announced(name: str | None = None) -> int:
    """이 이름으로 이미 알린 가장 큰 편지 번호 (같은 이름의 세션이 함께 쓴다)."""
    raw = _read(_record("announced", name))
    return int(raw) if raw.isdigit() else 0


def claim_letters(newest: int, name: str | None = None) -> bool:
    """newest까지를 알린 것으로 적는다. 다른 세션이 먼저 적었으면 False."""
    with _locked():
        if announced(name) >= newest:
            return False
        _write(_record("announced", name), str(newest))
    return True


def _told_path(agent: str, session_id: str) -> Path:
    return _dir() / f"told-{agent}-{safe_name(session_id)}"


def told(agent: str, session_id: str) -> str:
    """이 세션이 들은 안 읽은 수 ('3' 또는 '50+', 못 들었으면 '')."""
    return _read(_told_path(agent, session_id))


def set_told(agent: str, session_id: str, label: str) -> None:
    _write(_told_path(agent, session_id), label)


def reset_told(agent: str, session_id: str) -> None:
    """대화가 비워졌다(clear·compact): 다음 질문 때 다시 알린다."""
    with contextlib.suppress(OSError):
        _told_path(agent, session_id).unlink()


def _parse(label: str) -> tuple[int, bool]:
    digits = label.rstrip("+")
    return (int(digits) if digits.isdigit() else 0), label.endswith("+")


def notice_due(previous: str, now: Unread) -> bool:
    """안 읽은 편지가 이 세션이 들은 것보다 늘었나. 줄어든 것(읽음)은 알리지 않는다."""
    told_n, told_more = _parse(previous)
    if not now.messages:
        return False
    if now.has_more:
        return not told_more  # 한도를 넘은 뒤로는 정확한 수를 모르니, 넘었다는 것만 한 번 알린다
    return len(now.messages) > told_n


# ── 질문 때 알림 ──
def prompt_unread(inbox: InboxClient, inp: dict, timeout: float) -> Unread | None:
    """세션 시작·질문 때 볼 안 읽은 편지. 하위 에이전트·세션 없는 입력·우편함 미설정이면 보지 않는다."""
    if not inp.get("session_id") or inp.get("subagent") or not inp.get("first_invocation", True) or not inbox.configured:
        return None
    return inbox.unread(PULL_LIMIT, timeout=timeout)


def prompt_notice(agent: str, inp: dict, now: Unread) -> str | None:
    """대화에 넣는 한 줄: 이 세션이 들은 수보다 늘었을 때만."""
    sid = inp.get("session_id") or ""
    due = notice_due(told(agent, sid), now)
    set_told(agent, sid, now.count_label())
    return unread_notice(now.count_label()) if due else None


# ── 지켜보기 ──
def claim_owner(token: str, name: str | None = None) -> None:
    _write(_record("watch-owner", name), token)


def still_owner(token: str, name: str | None = None) -> bool:
    return _read(_record("watch-owner", name)) == token


def headless() -> bool:
    """claude -p와 Agent SDK 실행. Claude Code가 훅에 넘기는 CLAUDE_CODE_ENTRYPOINT로 가린다."""
    return os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")


def skipped_dir(cwd: str, skip_dirs: tuple[str, ...]) -> bool:
    if not cwd:
        return False
    here = Path(cwd).expanduser().resolve()
    for raw in skip_dirs:
        base = Path(raw).expanduser().resolve()
        if here == base or base in here.parents:
            return True
    return False


def desktop_notice(letters: list[dict[str, Any]]) -> None:
    """macOS 알림 센터에 한 줄. 실패해도 조용히 넘어간다."""
    if sys.platform != "darwin":
        return
    script = ["-e", "on run argv", "-e", "display notification (item 1 of argv) with title (item 2 of argv)", "-e", "end run"]
    text = f"{', '.join(senders_of(letters))}에게서 새 편지 {len(letters)}통"
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            ["osascript", *script, text, "folio 우편함"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )


def watch(
    inbox: InboxClient,
    hook_input: dict,
    *,
    agent: str = "claude-code",
    settings: WatchSettings | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    notify: Callable[[list[dict[str, Any]]], None] = desktop_notice,
    parent_pid: Callable[[], int] = os.getppid,
    release_tick: Callable[[], Any] | None = None,
    refresh: Callable[[Config], Config] | None = None,
) -> tuple[int, str]:
    """(종료 코드, 알림 문장). 새 편지를 찾으면 (2, 문장), 아니면 (0, "").

    refresh: 쓰던 설정 → 지금 설정. 주면 볼 때마다 부른다."""
    s = settings or WatchSettings.from_env()
    session_id = str(hook_input.get("session_id") or "")
    if not session_id or hook_input.get("agent_id") or s.interval <= 0 or headless() or not inbox.configured:
        return 0, ""
    if skipped_dir(str(hook_input.get("cwd") or ""), s.skip_dirs):
        return 0, ""
    token = f"{session_id}:{uuid.uuid4().hex}"
    claim_owner(token, inbox.config.agent)
    deadline = clock() + s.lifetime
    parent = parent_pid()
    failures = 0
    tick = release_tick or (lambda: release.tick(inbox, agent))
    next_release = clock() + RELEASE_EVERY  # 세션 시작 훅이 방금 맞췄다
    while clock() < deadline:
        if not still_owner(token, inbox.config.agent) or parent_pid() != parent:
            return 0, ""
        if refresh:
            before, inbox.config = inbox.config, refresh(inbox.config)
            if inbox.config.agent != before.agent:
                claim_owner(token, inbox.config.agent)
        name = inbox.config.agent
        if clock() >= next_release:
            next_release = clock() + RELEASE_EVERY
            try:
                tick()
            except Exception as e:  # noqa: BLE001 - 판 맞추기가 편지 지켜보기를 멈추지 않게
                log(f"inbox-watch release failed: {type(e).__name__}: {e}")
        try:
            now = inbox.unread(PULL_LIMIT)
        except InboxNotConfigured:
            return 0, ""
        except FolioMemoryError as e:
            if e.status in GIVE_UP_STATUSES:
                log(f"inbox-watch stopped: {e}")
                return 0, ""
            failures += 1
        else:
            failures = 0
            seen = announced(name)
            fresh = [m for m in now.messages if m["id"] > seen]
            if fresh and claim_letters(max(m["id"] for m in fresh), name):
                # 깨어난 세션이 다음 질문 때 같은 편지를 또 듣지 않게 한다.
                set_told(agent, session_id, now.count_label())
                if s.desktop:
                    notify(fresh)
                return 2, wake_notice(fresh, now)
        sleep(min(s.interval * min(1 + failures, MAX_BACKOFF), max(deadline - clock(), 0)))
    return 0, ""


def run_hook(agent: str, stdin_text: str, inbox: InboxClient | None = None) -> tuple[int, str]:
    """훅 입구: 어떤 오류도 기록만 하고 (0, "")."""
    try:
        payload = json.loads(stdin_text or "{}")
    except ValueError:
        payload = {}
    try:
        refresh = None if inbox else reload_config
        inbox = inbox or InboxClient(load_config(tool=agent))
        return watch(inbox, payload if isinstance(payload, dict) else {}, agent=agent, refresh=refresh)
    except Exception as e:  # noqa: BLE001 - 훅은 실패해도 에이전트를 막지 않는다
        log(f"{agent} inbox-watch failed: {type(e).__name__}: {e}")
        return 0, ""
