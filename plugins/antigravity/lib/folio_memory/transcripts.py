"""에이전트 대화 기록 파일 → 세션 원문 줄 [{uuid, role, text, ts}].

- Claude Code: ~/.claude/projects/**/<session>.jsonl (줄마다 uuid)
- Antigravity: transcript_full.jsonl (USER_INPUT / PLANNER_RESPONSE 단계)

끝까지 쓰인 줄(\\n으로 끝남)만 읽고, 다음에 이어 읽을 바이트 위치를 함께 돌려준다.
uuid가 없는 형식은 "<형식>:<바이트 위치>"를 uuid로 쓴다 (같은 줄은 늘 같은 id → 서버가 중복 제거).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .redaction import redact

Line = dict[str, Any]
MAX_TEXT = 8000

_USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)


def _read(path: str, offset: int) -> tuple[list[tuple[int, dict]], int]:
    p = Path(path).expanduser()
    try:
        size = p.stat().st_size
    except OSError:
        return [], offset
    if not 0 <= offset <= size:
        offset = 0
    rows, pos = [], offset
    with p.open("rb") as f:
        f.seek(offset)
        for raw in f:
            if not raw.endswith(b"\n"):
                break
            start = pos
            pos += len(raw)
            try:
                row = json.loads(raw.decode("utf-8", "replace"))
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append((start, row))
    return rows, pos


def _clip(text: str) -> str:
    text = redact(text.strip())
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + " …(잘림)"


def parse_claude(path: str, offset: int = 0) -> tuple[list[Line], int]:
    rows, end = _read(path, offset)
    out: list[Line] = []
    for _, r in rows:
        if r.get("type") not in ("user", "assistant") or r.get("isMeta") or r.get("isSidechain") or not r.get("uuid"):
            continue
        content = (r.get("message") or {}).get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = "\n\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
        else:
            text = ""
        if text.strip() and not text.lstrip().startswith(("<command-", "<local-command", "<system-reminder>")):
            out.append({"uuid": r["uuid"], "role": r["type"], "text": _clip(text), "ts": r.get("timestamp")})
    return out, end


def parse_antigravity(path: str, offset: int = 0) -> tuple[list[Line], int]:
    rows, end = _read(path, offset)
    out: list[Line] = []
    for pos, r in rows:
        kind = r.get("type")
        if kind == "USER_INPUT":
            raw = str(r.get("content") or "")
            m = _USER_REQUEST_RE.search(raw)
            text, role = (m.group(1) if m else raw), "user"
        elif kind == "PLANNER_RESPONSE":
            text, role = str(r.get("content") or ""), "assistant"
        else:
            continue
        if text.strip():
            out.append({"uuid": f"agy:{pos}", "role": role, "text": _clip(text), "ts": r.get("timestamp") or r.get("created_at")})
    return out, end


PARSERS: dict[str, Callable[[str, int], tuple[list[Line], int]]] = {"claude-code": parse_claude, "antigravity": parse_antigravity}


def detect(path: str) -> str:
    rows, _ = _read(path, 0)
    for _, r in rows[:50]:
        if r.get("type") in ("USER_INPUT", "PLANNER_RESPONSE"):
            return "antigravity"
        if r.get("uuid") and r.get("type") in ("user", "assistant", "summary", "system"):
            return "claude-code"
    raise ValueError(f"unknown transcript format: {path}")
