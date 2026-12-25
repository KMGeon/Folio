"""토큰 읽기. 새 입력 + 출력 + 캐시 읽기 + 캐시 쓰기를 모두 센다."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Tokens:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0

    @property
    def total(self) -> int:
        return self.input + self.output + self.cache_read + self.cache_write

    def __add__(self, o: Tokens) -> Tokens:
        return Tokens(self.input + o.input, self.output + o.output, self.cache_read + o.cache_read, self.cache_write + o.cache_write)

    def as_dict(self) -> dict:
        return {"input": self.input, "output": self.output, "cache_read": self.cache_read, "cache_write": self.cache_write, "total": self.total}


def claude_result(d: dict) -> tuple[Tokens, float]:
    """`claude -p --output-format json` 의 결과. 목표 판정자까지 든 modelUsage 를 쓴다. 이어 시킨 대화는 앞의 것까지 누적된 값이다."""
    t = Tokens()
    for m in (d.get("modelUsage") or {}).values():
        t += Tokens(m.get("inputTokens", 0), m.get("outputTokens", 0), m.get("cacheReadInputTokens", 0), m.get("cacheCreationInputTokens", 0))
    return t, float(d.get("total_cost_usd") or 0)


def claude_transcript(path: Path) -> Tokens:
    """대화 기록에서. 같은 응답이 여러 줄로 나뉘므로 응답 id마다 마지막 것 하나만 센다."""
    seen: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            m = json.loads(line).get("message")
        except ValueError:
            continue  # 강제로 끊기면 마지막 줄이 반쪽일 수 있다
        if isinstance(m, dict) and m.get("role") == "assistant" and m.get("id") and isinstance(m.get("usage"), dict):
            seen[m["id"]] = m["usage"]
    t = Tokens()
    for u in seen.values():
        t += Tokens(*(u.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")))
    return t


def claude_session(results: list[dict], transcript: Path | None) -> tuple[Tokens, float]:
    """대화 하나의 합. 결과 JSON 은 누적이라 가장 큰 하나만, 끊겨서 JSON 이 모자라면 대화 기록을 쓴다 (둘을 더하지 않는다)."""
    best, cost = max((claude_result(r) for r in results), key=lambda x: x[0].total, default=(Tokens(), 0.0))
    if transcript is not None and transcript.is_file():
        seen = claude_transcript(transcript)
        if seen.total > best.total:
            best = seen
    return best, cost


def _hermes(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)


def hermes_db(path: Path, cwd: str) -> tuple[Tokens, float]:
    """작업 폴더가 cwd 인 세션 전부의 합."""
    con = _hermes(path)
    try:
        row = con.execute(
            "select coalesce(sum(u.input_tokens),0), coalesce(sum(u.output_tokens),0), coalesce(sum(u.cache_read_tokens),0),"
            " coalesce(sum(u.cache_write_tokens),0), coalesce(sum(u.estimated_cost_usd),0)"
            " from session_model_usage u join sessions s on s.id = u.session_id where s.cwd = ?", (cwd,)).fetchone()
    finally:
        con.close()
    return Tokens(*(int(x) for x in row[:4])), float(row[4])


def hermes_unmetered_judges(path: Path, cwd: str) -> int:
    """작업 판의 판정자는 토큰이 남지 않는다. 이어진 턴 수 + 끝냈다고 신고한 횟수로 부른 횟수를 센다."""
    con = _hermes(path)
    try:
        rows = con.execute("select m.session_id, m.role, m.tool_calls from messages m join sessions s on s.id = m.session_id where s.cwd = ?", (cwd,)).fetchall()
    finally:
        con.close()
    users: dict[str, int] = {}
    handoffs = 0
    for sid, role, calls in rows:
        if role == "user":
            users[sid] = users.get(sid, 0) + 1
        for c in json.loads(calls or "[]"):
            handoffs += (c.get("function") or {}).get("name") in ("kanban_complete", "kanban_request_review")
    return sum(n - 1 for n in users.values()) + handoffs


def hermes_text(path: Path, cwd: str) -> str:
    con = _hermes(path)
    try:
        rows = con.execute("select coalesce(m.content,'') || ' ' || coalesce(m.tool_calls,'') from messages m join sessions s on s.id = m.session_id where s.cwd = ?", (cwd,)).fetchall()
    finally:
        con.close()
    return "\n".join(r[0] for r in rows)
