"""1계층 브리프를 파일로 둔다: 세션 시작 훅이 쓰고, 에이전트의 유저 지침 파일(CLAUDE.md)이 `@경로`로 가져온다.

이렇게 하면 브리프가 유저 범위 CLAUDE.md와 똑같이 들어간다 (같은 머리글·같은 무게, 하위 에이전트에게도).
Claude Code는 세션 시작 훅이 끝난 뒤 CLAUDE.md를 읽으므로 그 세션부터 새 브리프가 보인다.
서버에 못 닿으면 파일을 그대로 둬서 마지막 브리프가 남는다.
"""

from __future__ import annotations

import os
from pathlib import Path

from .state import safe_name, state_dir

HEADER = "<!-- folio-memory 브리프: 세션마다 자동으로 다시 쓰는 파일입니다. 이 파일을 고치지 말고 아래 방법으로 고치세요 -->"
# 에이전트 칸 아래에 붙는 안내: 이 칸은 에이전트가 자기 CLAUDE.md처럼 고친다.
OWN_NOTE = (
    "_이 칸은 이 에이전트가 관리한다: 이 기기·에이전트에만 맞는 경로·도구·설정이 바뀌거나 사용자가 "
    "'이 기기에선 앞으로 X'라고 하면 memory_brief로 읽고 memory_brief_update로 고친다. "
    "공용 칸(사용자에 대한 것)은 사용자가 Folio 웹 /brief에서만 고친다._"
)
INSTALL_NOTE = "# Folio 브리프 (공용 + 이 에이전트 칸, folio-memory가 관리)"


def path(agent: str) -> Path:
    return state_dir() / "brief" / f"{safe_name(agent)}.md"


def sections(data: dict, agent: str) -> list[tuple[str, str]]:
    """서버 응답 → (제목, 본문). 에이전트 칸 이름은 서버가 정한 것(토큰의 에이전트, 예: macbook).

    에이전트 칸은 비어 있어도 관리 안내를 넣는다 (에이전트가 채울 수 있게). 예전 서버(USER·MEMORY)도 받는다."""
    if "shared" not in data:
        out = [(k, v.strip()) for k, v in data.items() if isinstance(v, str)]
        return [(t, b) for t, b in out if b]
    out = []
    shared = (data.get("shared") or "").strip()
    if shared:
        out.append(("공용", shared))
    owner = data.get("agent") or agent
    if data.get("agent"):  # 칸이 있는 에이전트만 (이름 없는 키는 공용만)
        own = (data.get("agent_body") or "").strip() or "(비어 있음)"
        out.append((f"{owner} 전용", f"{own}\n\n{OWN_NOTE}"))
    return out


def render(data: dict, agent: str) -> str:
    parts = [f"## {t}\n{b}" for t, b in sections(data, agent)]
    return HEADER + "\n\n" + "\n\n".join(parts) + "\n" if parts else HEADER + "\n"


def write(agent: str, data: dict) -> Path:
    """바뀌었을 때만, 임시 파일에 쓰고 이름을 바꿔 (동시에 시작한 세션이 반쯤 쓴 파일을 읽지 않게)."""
    p = path(agent)
    text = render(data, agent)
    try:
        if p.read_text() == text:
            return p
    except OSError:
        pass
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(text)
    tmp.replace(p)
    return p


MAX_IMPORT_HOPS = 5  # Claude Code는 가져오기를 네 번까지 따라간다 (본 파일 + 4)


def instruction_files(agent: str) -> list[Path]:
    """이 세션의 에이전트가 실제로 읽는 유저 범위 지침 파일 (하나).

    Claude Code는 CLAUDE_CONFIG_DIR가 있으면 그 폴더의 CLAUDE.md만, 없으면 ~/.claude/CLAUDE.md를 읽는다."""
    if agent != "claude-code":
        return []  # Codex의 AGENTS.md에는 가져오기가 없고, Antigravity는 확인하지 않았다 → 훅이 대화에 바로 넣는다
    root = os.environ.get("CLAUDE_CONFIG_DIR")
    return [Path(root) / "CLAUDE.md" if root else Path.home() / ".claude" / "CLAUDE.md"]


def import_line(agent: str) -> str:
    return f"@{path(agent)}"


def _imports(file: Path) -> list[Path]:
    """파일 안의 `@경로` 가져오기 줄 (상대 경로는 그 파일 기준, ~ 풀기)."""
    out = []
    try:
        lines = file.read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        s = line.strip()
        if s.startswith("@") and len(s) > 1 and " " not in s:
            p = Path(os.path.expanduser(s[1:]))
            out.append(p if p.is_absolute() else file.parent / p)
    return out


def imported(agent: str) -> bool:
    """이 세션이 읽는 유저 지침 파일이 (가져오기를 따라가서라도) 이 브리프 파일을 가져오나."""
    want = path(agent).resolve()
    seen: set[Path] = set()
    todo = [(f, 0) for f in instruction_files(agent)]
    while todo:
        f, hops = todo.pop()
        key = f.resolve()
        if key in seen or hops > MAX_IMPORT_HOPS:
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
    want = import_line(agent)
    old = target.read_text() if target.exists() else ""
    if any(line.strip() == want for line in old.splitlines()):
        return target, False
    target.parent.mkdir(parents=True, exist_ok=True)
    sep = "" if not old or old.endswith("\n\n") else ("\n" if old.endswith("\n") else "\n\n")
    target.write_text(f"{old}{sep}{INSTALL_NOTE}\n{want}\n")
    return target, True
