"""Folio 흉내: 작업 장부와 감시자. 시간·죽음·진전은 코드가 보고, AI 는 답이 왔을 때 기준별 판정만 한다."""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .agents import Turn

STATES = ("done", "left", "blocked")
SKIP = {"__pycache__", ".git"}


@dataclass
class Outcome:
    outcome: str  # claimed_done · blocked · no_progress · timeout · resend_limit
    turns: int
    muse_note: str
    states: list[dict] = field(default_factory=list)


def _files(d: Path) -> list[Path]:
    return [p for p in sorted(d.rglob("*")) if p.is_file() and not SKIP & set(p.relative_to(d).parts)]


def fingerprint(d: Path) -> str:
    h = hashlib.sha256()
    for p in _files(d):
        h.update(str(p.relative_to(d)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def folder_digest(d: Path, before: set[str], limit: int = 24_000) -> str:
    """파일 목록 전부와, 새로 생기거나 바뀐 파일의 앞부분 (글자 한도를 고르게 나눈다)."""
    files = _files(d)
    lines = [f"{p.relative_to(d)} ({p.stat().st_size}바이트)" for p in files]
    fresh = [p for p in files if _mark(d, p) not in before]
    given = [p for p in files if p not in fresh and p.suffix == ".md"]
    show = given[:3] + fresh
    each = max(200, limit // max(1, len(show)))
    parts = [f"--- {p.relative_to(d)}\n{p.read_text(encoding='utf-8', errors='replace')[:each]}" for p in show]
    return "파일 목록\n" + "\n".join(lines) + "\n\n내용\n" + "\n".join(parts)[:limit]


def _mark(d: Path, p: Path) -> str:
    return f"{p.relative_to(d)}:{hashlib.sha256(p.read_bytes()).hexdigest()}"


def marks(d: Path) -> set[str]:
    return {_mark(d, p) for p in _files(d)}


def parse_states(text: str, n: int) -> list[dict] | None:
    m = re.search(r"\[.*\]", text, re.S)
    try:
        rows = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    if not isinstance(rows, list):
        return None
    got = {r.get("id"): r for r in rows if isinstance(r, dict) and r.get("state") in STATES}
    if set(got) != set(range(1, n + 1)):
        return None
    return [{"id": i, "state": "blocked" if got[i].get("needs_approval") is True else got[i]["state"], "note": str(got[i].get("note") or "")} for i in range(1, n + 1)]


def _judge(judge: Callable[[list[str], str, str], str], criteria: list[str], reply: str, digest: str) -> list[dict]:
    for _ in range(2):
        rows = parse_states(judge(criteria, reply, digest), len(criteria))
        if rows:
            return rows
    return [{"id": i, "state": "left", "note": "판정을 읽지 못함"} for i in range(1, len(criteria) + 1)]


def _left_text(criteria: list[str], states: list[dict]) -> str:
    return "\n".join(f"- {criteria[s['id'] - 1]}" + (f"\n  (확인한 것: {s['note']})" if s["note"] else "") for s in states if s["state"] == "left")


def resend_prompt(criteria: list[str], states: list[dict]) -> str:
    return f"맡긴 일이 아직 남아 있습니다. 묻거나 중간 보고로 멈추지 말고, 남은 것을 이어서 끝까지 해 주세요.\n\n남은 기준\n{_left_text(criteria, states)}"


def ledger_summary(ledger: dict) -> str:
    rows = [f"{i}번째: {e['event']} — {e['reply'][-300:]}" for i, e in enumerate(ledger["events"], 1)]
    return "\n".join(rows)[-2000:]


def supervise(agent, judge, prompt: str, criteria: list[str], d: Path, deadline: float, ledger_path: Path, max_stale: int = 3, max_resends: int = 10) -> Outcome:
    ledger: dict = {"task": prompt, "criteria": criteria, "events": [], "muse_note": ""}
    states = [{"id": i, "state": "left", "note": ""} for i in range(1, len(criteria) + 1)]
    before = marks(d)
    seen, best, stale, turns = fingerprint(d), 0, 0, 0

    def save(event: str, turn: Turn | None) -> None:
        ledger["events"].append({"at": time.time(), "event": event, "session_id": turn.session_id if turn else None, "reply": turn.text if turn else "", "states": states})
        ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")

    def finish(why: str) -> Outcome:
        def names(state: str) -> str:
            return "; ".join(criteria[s["id"] - 1] for s in states if s["state"] == state) or "없음"
        reasons = {"claimed_done": "모든 기준을 확인함", "blocked": "사람의 결정이 필요하거나 더 할 수 없음", "no_progress": f"{max_stale}번 연속 진전이 없음",
                   "timeout": "시간 한도를 넘음", "resend_limit": f"{max_resends}번 다시 시켰지만 남음"}
        ledger["muse_note"] = f"맡긴 일: {prompt.splitlines()[0][:120]}\n결과: {why} ({reasons[why]})\n끝난 기준: {names('done')}\n남은 기준: {names('left')}\n막힌 기준: {names('blocked')}"
        ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")
        return Outcome(why, turns, ledger["muse_note"], states)

    def fresh_start() -> Turn:
        text = f"{prompt}\n\n앞서 하던 대화가 끊겼습니다. 폴더에 이미 된 것이 있으니 처음부터 다시 하지 말고 이어서 하세요.\n\n작업 기록\n{ledger_summary(ledger)}\n\n남은 기준\n{_left_text(criteria, states)}"
        return agent.start(text, d, deadline)

    turn = agent.start(prompt, d, deadline)
    while True:
        turns += 1
        if turn.timed_out or time.time() >= deadline:
            save("시간 초과", turn)
            return finish("timeout")
        if turn.died:
            save("응답 없이 끊김", turn)
        else:
            states = _judge(judge, criteria, turn.text, folder_digest(d, before))
            save("답이 옴", turn)
            kinds = {s["state"] for s in states}
            if kinds == {"done"}:
                return finish("claimed_done")
            if "left" not in kinds:
                return finish("blocked")
        now, done = fingerprint(d), sum(s["state"] == "done" for s in states)
        # 처음 지시(turns == 1)는 재지시가 아니므로 진전이 없어도 세지 않는다
        stale = 0 if turns == 1 or now != seen or done > best else stale + 1
        seen, best = now, max(best, done)
        if stale >= max_stale:
            return finish("no_progress")
        if turns > max_resends:
            return finish("resend_limit")
        if turn.died:
            again = agent.resume(turn.session_id, resend_prompt(criteria, states), d, deadline) if turn.session_id else None
            if again is None or (again.died and not again.text):
                again = fresh_start()
            turn = again
        else:
            turn = agent.resume(turn.session_id, resend_prompt(criteria, states), d, deadline)
