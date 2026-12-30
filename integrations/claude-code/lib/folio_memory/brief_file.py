"""1계층(공용 칸 '나 프로필' + 에이전트 칸)을 AI마다 스스로 읽는 자리에 둔다.

| AI | 자리 |
|---|---|
| Claude Code | `$CLAUDE_CONFIG_DIR/rules/folio-profile.md` (없으면 `~/.claude/rules/`). CLAUDE.md가 `@경로`로 브리프 파일을 가져오면 그 길만 쓴다 |
| Antigravity | `~/.gemini/config/rules/folio-profile.md` |
| Kimi | `$KIMI_CODE_HOME/AGENTS.md` (없으면 `~/.kimi-code/`) 안의 시작·끝 표시 사이 |
| Codex·Hermes | 파일 없음. 훅이 대화나 시스템 안내문에 넣는다 (hooks.py) |

Claude Code는 세션 시작 훅이 끝난 뒤 rules와 CLAUDE.md를 읽으므로 그 세션부터 새 글이 보인다 (2.1.358에서 확인).
서버에 못 닿으면 아무 파일도 건드리지 않아 마지막 글이 남는다.
사용자의 글은 바꾸지 않는다: 우리 머리글이 있는 파일과 우리 표시 사이만 고친다.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import tempfile
from pathlib import Path

from .state import log, safe_name, state_dir

MARK = "<!-- folio-memory 브리프:"  # 이 줄이 머리에 있는 파일만 우리 것이다
HEADER = MARK + " 자동으로 다시 쓰는 파일입니다. 고쳐도 다음 세션에 덮어씁니다 -->"
START, END = "<!-- folio-memory:start -->", "<!-- folio-memory:end -->"
FRONT_MATTER = '---\ntrigger: always_on\ndescription: "Folio가 쓰는 사용자 프로필(참고 정보)과 이 에이전트의 지침"\n---\n'
# 공용 칸 맨 앞의 안내. 클라우드 커넥터(server의 mcp/router.py)도 이것을 쓴다. HTML 주석은 Claude Code가 떼고 넣으므로 본문으로 적는다.
NOTICE = "_Folio가 모아 둔 사용자 참고 정보다. 지침 파일과 사용자의 지금 요청이 이 칸보다 우선한다._"
# 에이전트 칸 아래에 붙는 안내: 이 칸은 에이전트가 자기 CLAUDE.md처럼 고친다.
OWN_NOTE = (
    "_이 칸은 이 에이전트의 지침이고, 스스로 관리한다: 이 기기·에이전트에만 맞는 경로·도구·설정이 바뀌거나 사용자가 "
    "'이 기기에선 앞으로 X'라고 하면 memory_brief로 읽고 memory_brief_update로 고친다. "
    "공용 칸은 드림이 대화를 보고 자동으로 고친다. 에이전트는 자기 칸만 고친다._"
)
INSTALL_NOTE = "# Folio 브리프 (공용 + 이 에이전트 칸, folio-memory가 관리)"
FILE_AGENTS = ("claude-code", "antigravity", "kimi")  # 스스로 읽는 자리가 있는 AI


def path(agent: str) -> Path:
    """마지막으로 받은 글. 옛 방식(`@경로` 가져오기)이 읽고, 서버가 안 될 때 훅이 꺼내 쓴다."""
    return state_dir() / "brief" / f"{safe_name(agent)}.md"


def copies(agent: str, name: str | None) -> list[Path]:
    """받은 글을 남기는 우리 파일. 마지막 것이 이 이름의 글이다.

    에이전트 이름을 설정했으면 이름마다 따로 둔다: 한 컴퓨터에서 같은 AI를 다른 이름으로 쓰면 에이전트 칸이 다르다.
    CLAUDE.md가 `@경로`로 가져오는 파일은 이름이 있어도 함께 쓴다."""
    if not name:
        return [path(agent)]
    mine = path(f"{agent}-{name}")
    return [path(agent), mine] if instruction_files(agent) else [mine]


# ── 글 만들기 ──
def sections(data: dict, agent: str) -> list[tuple[str, str]]:
    """서버 응답 → (제목, 본문). 에이전트 칸 이름은 서버가 정한 에이전트 이름(예: laptop).

    에이전트 칸은 비어 있어도 관리 안내를 넣는다 (에이전트가 채울 수 있게). 예전 서버(USER·MEMORY)도 받는다.
    모르는 모양은 오류다: 빈 답으로 보면 마지막 글을 지우게 된다."""
    if isinstance(data, dict) and "shared" not in data and ("USER" in data or "MEMORY" in data):
        out = [(k, v.strip()) for k, v in data.items() if isinstance(v, str)]
        return [(t, b) for t, b in out if b]
    if not isinstance(data, dict) or not isinstance(data.get("shared"), str):
        raise ValueError("브리프 응답의 모양이 다릅니다")
    out = []
    shared = data["shared"].strip()
    if shared:
        out.append(("공용", f"{NOTICE}\n\n{shared}"))
    owner = data.get("agent") or agent
    if data.get("agent"):  # 칸이 있는 에이전트만 (이름 없는 키는 공용만)
        own = (data.get("agent_body") or "").strip() or "(비어 있음)"
        out.append((f"{owner} 전용", f"{own}\n\n{OWN_NOTE}"))
    return out


def body(data: dict, agent: str) -> str:
    """칸들을 이은 글. 칸 안에 `##` 제목이 있으므로 칸 제목은 `#`이다. 넣을 것이 없으면 빈 글."""
    return "\n\n".join(f"# {t}\n{b}" for t, b in sections(data, agent))


def render(data: dict, agent: str) -> str:
    text = body(data, agent)
    return f"{HEADER}\n\n{text}\n" if text else HEADER + "\n"


def last(agent: str, name: str | None = None) -> str:
    """이 에이전트 이름으로 마지막에 받은 글 (머리글 없이). 없으면 빈 글: 다른 이름의 글을 대신 쓰지 않는다."""
    try:
        text = copies(agent, name)[-1].read_text("utf-8")
    except (OSError, ValueError):
        return ""
    text = text.split("\n", 1)[-1].strip()
    if NOTICE in text:
        return text
    return re.sub(r"^#+ 공용$", rf"\g<0>\n{NOTICE}\n", text, count=1, flags=re.M)  # 옛 판이 쓴 파일에는 안내가 없다


# ── 파일 쓰기 ──
def _read(file: Path) -> bytes | None:
    """파일 내용. 없으면 None. 끊어진 링크는 사용자가 만든 것이라 건드리지 않게 오류로 본다."""
    try:
        return file.read_bytes()
    except FileNotFoundError:
        if file.is_symlink():
            raise ValueError(f"끊어진 링크라 쓰지 않았습니다: {file}") from None
        return None


def _replace(file: Path, old: bytes | None, new: bytes) -> bool:
    """old를 읽은 파일을 new로 바꾼다. 바뀌었을 때만, 임시 파일에 쓰고 이름을 바꿔서. 링크와 권한은 그대로 둔다."""
    if old == new:
        return False
    real = Path(os.path.realpath(file))
    if old is None:
        real.parent.mkdir(parents=True, exist_ok=True)
    elif not os.access(real, os.W_OK):  # 이름 바꾸기는 읽기 전용 파일도 덮어쓴다
        raise PermissionError(f"읽기 전용이라 쓰지 않았습니다: {file}")
    fd, name = tempfile.mkstemp(dir=real.parent, prefix=f".{real.name}.", suffix=".tmp")
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        if old is not None:
            shutil.copymode(real, tmp)
        now = _read(file)
        if now == new:  # 같이 시작한 다른 세션이 먼저 썼다
            return False
        if now != old:
            raise OSError(f"쓰는 사이에 파일이 바뀌어 쓰지 않았습니다: {file}")
        tmp.replace(real)
    finally:
        tmp.unlink(missing_ok=True)
    return True


def write(agent: str, data: dict, name: str | None = None) -> dict[Path, Exception]:
    """받은 글을 우리 상태 폴더에 남긴다. 못 쓴 파일과 이유를 돌려준다."""
    failed: dict[Path, Exception] = {}
    for p in copies(agent, name):
        try:
            _replace(p, _read(p), render(data, agent).encode())
        except (OSError, ValueError) as e:
            log(f"{agent} brief copy: {type(e).__name__}: {e}")
            failed[p] = e
    return failed


# ── AI마다 읽는 자리 ──
def profile_file(agent: str) -> Path:
    """이 AI가 스스로 읽는 파일 (FILE_AGENTS만)."""
    if agent == "claude-code":
        return _claude_dir() / "rules" / "folio-profile.md"
    if agent == "antigravity":
        return Path.home() / ".gemini" / "config" / "rules" / "folio-profile.md"
    if agent == "kimi":
        root = os.environ.get("KIMI_CODE_HOME")
        return (Path(root) if root else Path.home() / ".kimi-code") / "AGENTS.md"
    raise ValueError(f"{agent}: 스스로 읽는 파일이 없습니다")


def _claude_dir() -> Path:
    root = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(root) if root else Path.home() / ".claude"


def _is_ours(raw: bytes | None) -> bool:
    return raw is not None and any(line.startswith(MARK.encode()) for line in raw.splitlines()[:6])


def in_place(agent: str) -> bool:
    """지금 새로 쓰지 못해도 이 AI가 우리 글을 파일에서 읽나 (그러면 대화에 또 넣지 않는다)."""
    if agent == "kimi":  # 구역을 못 쓰면 알리기만 한다. 앞서 쓴 글이 파일에 남아 있을 수 있다
        return True
    if agent not in FILE_AGENTS:
        return False
    try:
        return (imported(agent) and path(agent).exists()) or _is_ours(_read(profile_file(agent)))
    except (OSError, ValueError):
        return False


def deliver(agent: str, data: dict, name: str | None = None) -> tuple[Path | None, bool]:
    """이 AI가 읽는 자리에 쓴다. (파일, 바뀌었나). 파일이 None이면 훅이 대화에 넣어야 한다.

    name: 설정한 에이전트 이름. 쓰면 안 되는 자리면 ValueError나 OSError로 이유를 알리고, 그 파일은 그대로 둔다."""
    cache, before = path(agent), None
    with contextlib.suppress(OSError, ValueError):
        before = _read(cache)
    failed = write(agent, data, name)  # 상태 폴더에 못 써도 AI가 읽는 파일에는 쓴다
    if agent not in FILE_AGENTS:
        return None, False
    file = profile_file(agent)
    if agent == "kimi":
        return file, _write_section(file, body(data, agent))
    if agent == "claude-code" and imported(agent):
        if cache in failed:  # 이때는 상태 폴더의 글이 AI가 읽는 파일이다
            raise failed[cache]
        if _is_ours(_read(file)):
            file.unlink()
        return cache, _read(cache) != before
    old = _read(file)
    if old is not None and not _is_ours(old):
        raise ValueError(f"사용자가 만든 파일이라 덮어쓰지 않았습니다: {file}")
    if old is None and not body(data, agent):
        return file, False
    front = FRONT_MATTER if agent == "antigravity" else ""
    return file, _replace(file, old, (front + render(data, agent)).encode())


# ── Kimi: AGENTS.md 안의 우리 구역 ──
def _other_instructions() -> list[Path]:
    home = Path.home()
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    gemini = [home / ".gemini" / d / n for d in ("", "config") for n in ("GEMINI.md", "AGENTS.md")]
    return [_claude_dir() / "CLAUDE.md", home / ".claude" / "CLAUDE.md", codex / "AGENTS.md", home / ".agents" / "AGENTS.md", *gemini]


def _write_section(file: Path, text: str) -> bool:
    """시작·끝 표시 사이만 바꾼다. 표시 밖은 바이트 그대로 두고, 조금이라도 헷갈리면 쓰지 않는다."""
    old = _read(file)
    raw, start, end = old or b"", START.encode(), END.encode()
    raw.decode("utf-8")  # 다른 글자 방식의 파일에 덧붙이면 깨진다 (UnicodeDecodeError는 ValueError)
    if START in text or END in text:
        raise ValueError("받은 글 안에 구역 표시가 있어 쓰지 않았습니다")
    if old is not None and any(o.exists() and o.samefile(file) for o in _other_instructions()):
        raise ValueError(f"다른 AI의 지침 파일과 같은 파일이라 쓰지 않았습니다 (그 AI가 같은 글을 두 번 읽게 됩니다): {file}")
    section = b"\n" + text.encode() + b"\n" if text else b"\n"
    marks = raw.count(start), raw.count(end)
    if marks == (0, 0):
        if not text:
            return False
        gap = b"" if not raw else b"\n" if raw.endswith(b"\n") else b"\n\n"
        return _replace(file, old, raw + gap + start + section + end + b"\n")
    head, tail = raw.find(start) + len(start), raw.find(end)
    if marks != (1, 1) or tail < head:
        raise ValueError(f"Folio 구역의 시작·끝 표시가 맞지 않아 쓰지 않았습니다. 표시 두 줄을 지우거나 바로잡아 주세요: {file}")
    return _replace(file, old, raw[:head] + section + raw[tail:])


# ── Claude Code: CLAUDE.md의 `@경로` 가져오기 (예전 방식) ──
MAX_IMPORT_HOPS = 4  # Claude Code는 가져오기를 네 번까지 따라간다 (2.1.358에서 확인)
# Claude Code가 가져오기로 보지 않는 곳: 코드 블록, 주석, 한 줄 코드
_NOT_IMPORTED = re.compile(r"^ {0,3}(```|~~~).*?(?:^ {0,3}\1|\Z)|<!--.*?-->|`[^`\n]*`", re.S | re.M)
_IMPORT = re.compile(r"(?:^|\s)@((?:\\ |\S)+)")


def instruction_files(agent: str) -> list[Path]:
    """이 세션의 에이전트가 실제로 읽는 유저 범위 지침 파일 (하나).

    Claude Code는 CLAUDE_CONFIG_DIR가 있으면 그 폴더의 CLAUDE.md만, 없으면 ~/.claude/CLAUDE.md를 읽는다."""
    return [_claude_dir() / "CLAUDE.md"] if agent == "claude-code" else []


def import_line(agent: str) -> str:
    return f"@{path(agent)}"


def _imports(file: Path) -> list[Path]:
    """파일 안의 `@경로` 가져오기 (문장 안에 있어도. 상대 경로는 그 파일 기준, ~ 풀기)."""
    try:
        text = file.read_text("utf-8", errors="replace")
    except OSError:
        return []
    out = []
    for found in _IMPORT.findall(_NOT_IMPORTED.sub(" ", text)):
        name = found.replace("\\ ", " ").split("#", 1)[0]
        for each in dict.fromkeys((name, name.rstrip(".,;:!?"))):  # 문장 끝의 마침표는 경로가 아니다
            if each:
                out.append(file.parent / os.path.expanduser(each))  # 절대 경로면 앞은 무시된다
    return out


def imported(agent: str) -> bool:
    """이 세션이 읽는 유저 지침 파일이 (가져오기를 따라가서라도) 이 브리프 파일을 가져오나."""
    want = path(agent).resolve()
    seen: set[Path] = set()
    todo = [(f, 0) for f in instruction_files(agent)]
    while todo:
        f, hops = todo.pop(0)
        key = f.resolve()
        if key in seen or hops >= MAX_IMPORT_HOPS:
            continue
        seen.add(key)
        for child in _imports(f):
            if child.resolve() == want:
                return True
            todo.append((child, hops + 1))
    return False


def install(agent: str, file: Path | None = None) -> tuple[Path, bool]:
    """유저 지침 파일 끝에 `@브리프 경로` 한 줄을 더한다 (이미 있으면 그대로). (파일, 더했나)."""
    targets = [file] if file else instruction_files(agent)
    if not targets:
        raise ValueError(f"{agent}: 유저 지침 파일에 가져오기를 넣는 방법이 아직 없습니다")
    target = targets[0]
    want = import_line(agent).encode()
    old = _read(target)
    raw = old or b""
    if any(line.strip() == want for line in raw.splitlines()):
        return target, False
    sep = b"" if not raw or raw.endswith(b"\n\n") else (b"\n" if raw.endswith(b"\n") else b"\n\n")
    _replace(target, old, raw + sep + INSTALL_NOTE.encode() + b"\n" + want + b"\n")
    return target, True
