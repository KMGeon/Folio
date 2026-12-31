"""우편함 버전 동기화: 원하는 판을 읽고, 다르면 고정된 명령으로 스스로 업데이트하고, 자기 판을 보고한다.

    주인이 folio 웹 우편함에서 [모두 업데이트]  →  server 의 "원하는 판" 한 줄이 바뀐다 (편지는 없다)
    세션 시작 훅 · 지켜보기(10분마다)  →  tick()
        GET /mcp/inbox/release  →  plugin_version 이 내 판과 다르고 이 (판, released_at) 으로 처음이면
            뒤에서 `folio-memory release-apply <판>`  →  UPDATE_COMMANDS 를 차례로 (기다리지 않는다)
        PUT /mcp/inbox/me {version, check_ok, check_detail}  →  웹 현황표

지키는 것
- 실행하는 명령은 UPDATE_COMMANDS 뿐이다. server 가 주는 것은 판 번호이고, 판 모양(숫자 세 마디)이 아니면 무시한다.
  판 번호도 명령에 끼워 넣지 않는다 (`claude plugin update`는 마켓의 최신 판으로 올린다).
- 같은 (판, released_at) 으로는 한 번만 띄운다: 시도 파일을 O_CREAT|O_EXCL 로 만든 쪽만 (여러 세션이 동시에 시작해도).
  버튼을 다시 누르면 released_at 이 달라져 다시 시도한다.
- 업데이트는 Claude Code 만. Antigravity 와 Codex 는 보고만 한다.
  Codex 는 훅이 바뀌면 사람이 다시 허락할 때까지 훅을 끄므로, 모르는 사이에 올리면 기억이 조용히 멈춘다.
- 어떤 오류도 기록 파일에만 남긴다 (훅은 에이전트를 막지 않는다).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ._version import __version__
from .config import load_config
from .inbox import InboxClient
from .redaction import redact
from .state import log, state_dir
from .transport import FolioMemoryError

if TYPE_CHECKING:  # 약속한 버전은 3.10 이상이다 (pyproject.toml). TypeGuard 가 없는 3.9(macOS 기본 python3)에서도 훅이 멈추지는 않게 한다
    from typing import TypeGuard

UPDATE_COMMANDS: tuple[tuple[str, ...], ...] = (
    ("claude", "plugin", "marketplace", "update", "folio-memory"),
    ("claude", "plugin", "update", "folio-memory@folio-memory"),
)
UPDATING_AGENTS = ("claude-code",)
VERSION_RE = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,4}$")  # server inbox/release.py VERSION_PATTERN 과 같다
REQUEST_TIMEOUT = 1.5  # 세션 시작 훅 한도(5초) 안에서 읽기·보고 두 번
APPLY_TIMEOUT = 300  # 명령 하나의 한도
MAX_DETAIL_CHARS = 500
OK_DETAIL = "기억·우편함 연결 정상"


def _dir() -> Path:
    d = state_dir() / "release"
    d.mkdir(parents=True, exist_ok=True)
    return d


def valid(target: Any) -> TypeGuard[str]:
    return isinstance(target, str) and bool(VERSION_RE.match(target))


def _attempt(target: str, released_at: str) -> Path:
    key = hashlib.sha1(f"{target}\n{released_at}".encode()).hexdigest()[:16]
    return _dir() / f"attempt-{key}"


def claim(target: str, released_at: str) -> bool:
    """이 (판, released_at) 의 업데이트를 맡는다. 처음 부른 한 곳만 True (파일을 O_EXCL 로 만든다)."""
    try:
        fd = os.open(_attempt(target, released_at), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        f.write(f"{target} {released_at}\n")
    return True


def last_result() -> dict[str, Any] | None:
    try:
        data = json.loads((_dir() / "last.json").read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _record(target: str, ok: bool, detail: str) -> None:
    path = _dir() / "last.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"target": target, "ok": ok, "detail": detail, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, ensure_ascii=False)
    )
    tmp.replace(path)


def check(target: Any) -> tuple[bool, str]:
    """보고할 점검 결과. 실패는 '지금 원하는 판으로 올리다 실패했고 아직 그 판이 아닐 때'만 (손으로 올렸으면 옛 실패는 잊는다)."""
    last = last_result()
    if valid(target) and target != __version__ and last and last.get("target") == target and last.get("ok") is False:
        return False, f"{target} 업데이트 실패: {last.get('detail') or '이유 없음'}"
    return True, OK_DETAIL


def spawn_apply(target: str) -> None:
    """`release-apply <판>` 을 뒤에서 띄운다. 훅은 기다리지 않는다."""
    lib = str(Path(__file__).resolve().parents[1])  # folio_memory 가 든 폴더 (플러그인 lib/ 또는 설치 위치)
    code = f"import sys; sys.path.insert(0, {lib!r}); from folio_memory.cli import main; sys.exit(main(['release-apply', {target!r}]))"
    with (_dir() / "apply.log").open("a") as out:
        subprocess.Popen(  # noqa: S603 - 고정된 인자와 판 모양을 확인한 target 뿐
            [sys.executable, "-c", code],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
            close_fds=True,
        )


def tick(
    inbox: InboxClient,
    agent: str,
    timeout: float = REQUEST_TIMEOUT,
    spawn: Callable[[str], None] | None = None,
) -> dict | None:
    """원하는 판을 읽고 (필요하면 업데이트를 띄우고) 자기 판을 보고한다. 보고 답, 못 했으면 None."""
    spawn = spawn or spawn_apply
    if not inbox.configured:
        return None
    try:
        want = inbox.release(timeout=timeout)
    except FolioMemoryError as e:  # 읽지 못해도 내 판은 보고한다
        log(f"release: 원하는 판을 읽지 못함: {e}")
        want = {}
    target, released_at = want.get("plugin_version"), str(want.get("released_at") or "")
    ok, detail = check(target)
    if agent in UPDATING_AGENTS and valid(target) and target != __version__ and claim(target, released_at):
        try:
            spawn(target)
            ok, detail = True, f"{target} 업데이트 시작 (지금 {__version__}, 새 세션부터 적용)"
        except OSError as e:
            _attempt(target, released_at).unlink(missing_ok=True)  # 다음 tick 에서 다시 해 본다
            ok, detail = False, f"{target} 업데이트를 띄우지 못함: {e}"
    elif valid(target) and target != __version__ and agent not in UPDATING_AGENTS:
        detail = f"{target} 이 나왔습니다 (지금 {__version__}, 이 에이전트는 손으로 업데이트)"
    try:
        return inbox.report(__version__, ok, detail, timeout=timeout)
    except FolioMemoryError as e:
        log(f"release: 보고하지 못함: {e}")
        return None


def _tail(text: str | bytes | None) -> str:
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    return " ".join((text or "").split())[-200:]


def apply(target: str, run: Callable[..., Any] = subprocess.run, inbox: InboxClient | None = None) -> int:
    """UPDATE_COMMANDS 를 차례로 돌리고 결과를 last.json 에 적은 뒤 바로 보고한다. 종료 코드 0 = 성공."""
    if not valid(target):
        log(f"release-apply: 판 모양이 아님: {target!r}")
        return 2
    ok, detail = True, f"{target} 받음, 새 세션부터 적용"
    for cmd in UPDATE_COMMANDS:
        try:
            r = run(list(cmd), capture_output=True, text=True, timeout=APPLY_TIMEOUT)
        except FileNotFoundError:
            ok, detail = False, "claude 명령을 찾지 못함"
            break
        except subprocess.TimeoutExpired:
            ok, detail = False, f"'{' '.join(cmd)}' 가 {APPLY_TIMEOUT}초 안에 끝나지 않음"
            break
        if r.returncode != 0:
            ok, detail = False, f"'{' '.join(cmd)}' 종료 코드 {r.returncode}: {_tail(r.stderr) or _tail(r.stdout)}"
            break
    detail = redact(detail)[:MAX_DETAIL_CHARS]
    _record(target, ok, detail)
    log(f"release-apply {target}: {'성공' if ok else '실패'} · {detail}")
    with contextlib.suppress(Exception):  # 보고는 덤: 다음 세션 시작 때 다시 한다
        (inbox or InboxClient(load_config(tool=UPDATING_AGENTS[0]))).report(
            __version__, ok, detail if not ok else f"{detail} (지금 {__version__})"
        )
    return 0 if ok else 1
