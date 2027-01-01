"""에이전트 대화 기록 파일 → 세션 원문 줄 [{uuid, role, text, ts}].

- Claude Code: ~/.claude/projects/**/<session>.jsonl (줄마다 uuid)
- Antigravity: transcript_full.jsonl (USER_INPUT / PLANNER_RESPONSE 단계)
- Codex: ~/.codex/sessions/**/rollout-*.jsonl. 화면에 보인 말만 남는 event_msg 줄을 읽는다.
  모델에 보낸 response_item 줄에는 환경 안내·훅이 넣은 기억·하위 에이전트가 물려받은 대화까지 섞여 있다.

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


def clip(text: str) -> str:
    text = redact(text.strip())
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + " …(잘림)"


# Orca가 예약 실행을 시작할 때 지시 앞에 붙이는 문장
_ORCA_AUTOMATION = "[Orca sent this automation run."


def _claude_role(row: dict, text: str) -> str:
    """사용자 줄로 적혔어도 사람이 한 말이 아니면(작업 알림, 예약 실행의 지시) automation."""
    if row["type"] != "user":
        return row["type"]
    origin = row.get("origin")
    kind = origin.get("kind") if isinstance(origin, dict) else None
    return "automation" if kind not in (None, "human") or text.lstrip().startswith(_ORCA_AUTOMATION) else "user"


def parse_claude(path: str, offset: int = 0) -> tuple[list[Line], int]:
    rows, end = _read(path, offset)
    out: list[Line] = []
    for _, r in rows:
        if r.get("type") not in ("user", "assistant") or r.get("isMeta") or r.get("isSidechain") or not r.get("uuid"):
            continue
        if r.get(
            "isCompactSummary"
        ):  # 대화를 줄일 때 쓰는 요약문: 이미 올린 대화를 다시 적은 글이라, 도중에 바뀐 결정이 사실처럼 또 올라간다
            continue
        content = (r.get("message") or {}).get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = "\n\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
        else:
            text = ""
        if text.strip() and not text.lstrip().startswith(("<command-", "<local-command", "<system-reminder>")):
            out.append({"uuid": r["uuid"], "role": _claude_role(r, text), "text": clip(text), "ts": r.get("timestamp")})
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
            out.append({"uuid": f"agy:{pos}", "role": role, "text": clip(text), "ts": r.get("timestamp") or r.get("created_at")})
    return out, end


# Codex 이벤트 이름 → 말한 쪽. 0.17x부터는 item_completed 안의 item, 그 전에는 이벤트 자체가 말 한마디다.
_CODEX_ITEMS = {"UserMessage": "user", "AgentMessage": "assistant"}
_CODEX_EVENTS = {"user_message": "user", "agent_message": "assistant"}


def parse_codex(path: str, offset: int = 0) -> tuple[list[Line], int]:
    rows, end = _read(path, offset)
    out: list[Line] = []
    for pos, r in rows:
        event = r.get("payload")
        if r.get("type") != "event_msg" or not isinstance(event, dict):
            continue
        item = event.get("item") if event.get("type") == "item_completed" else None
        if isinstance(item, dict):
            role, uid = _CODEX_ITEMS.get(str(item.get("type"))), item.get("id")
            parts = item.get("content") or []
            text = "\n\n".join(str(b.get("text") or "") for b in parts if isinstance(b, dict) and str(b.get("type")).lower() == "text")
        else:
            role, uid = _CODEX_EVENTS.get(str(event.get("type"))), None
            text = str(event.get("message") or "")
        if role and text.strip():
            out.append({"uuid": str(uid or f"codex:{pos}"), "role": role, "text": clip(text), "ts": r.get("timestamp")})
    return out, end


PARSERS: dict[str, Callable[[str, int], tuple[list[Line], int]]] = {
    "claude-code": parse_claude,
    "antigravity": parse_antigravity,
    "codex": parse_codex,
}


def detect(path: str) -> str:
    rows, _ = _read(path, 0)
    for _, r in rows[:50]:
        if r.get("type") == "session_meta" and isinstance(r.get("payload"), dict):
            return "codex"
        if r.get("type") in ("USER_INPUT", "PLANNER_RESPONSE"):
            return "antigravity"
        if r.get("uuid") and r.get("type") in ("user", "assistant", "summary", "system"):
            return "claude-code"
    raise ValueError(f"unknown transcript format: {path}")
