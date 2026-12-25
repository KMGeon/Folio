"""판정. 규칙과 순서는 결과를 보기 전에 정했다 (README '판정 규칙')."""

from __future__ import annotations

from .runner import AGENTS, METHODS
from .tasks import TASKS

JUDGE_ESTIMATE = 3000  # Hermes 작업 판 판정 1회의 어림 토큰 (기록에 남지 않는다)
ROUNDS = 3


def _expected(stage: str, dropped: str | None) -> set[tuple]:
    out = {(1, t, a, m) for t in TASKS for a in AGENTS for m in METHODS}
    if stage == "final":
        out |= {(r, t, a, m) for r in range(2, ROUNDS + 1) for t in TASKS for a in AGENTS if a != dropped for m in METHODS}
    return out


def _by_agent(rows: list[dict], estimate: bool) -> dict:
    out = {}
    for a in AGENTS:
        mine = {m: [r for r in rows if r["agent"] == a and r["method"] == m] for m in METHODS}
        if not mine["B"] or not mine["C"]:
            continue
        tokens = {m: sum(r["tokens"]["total"] + (r["unmetered_judge_calls"] * JUDGE_ESTIMATE if estimate else 0) for r in rs) for m, rs in mine.items()}
        out[a] = {**{m: sum(r["passed"] for r in rs) for m, rs in mine.items()}, "n": len(mine["B"]), "tokens": tokens, "ratio": round(tokens["C"] / tokens["B"], 4)}
    return out


def _diff_pp(s: dict) -> float:
    return round((s["C"] - s["B"]) * 100 / s["n"], 4)


def _round1(by: dict) -> tuple[str, str]:
    total = {m: sum(s[m] for s in by.values()) for m in METHODS}
    if total["A"] >= total["B"]:
        return "change_tasks", f"A {total['A']}개 ≥ B {total['B']}개: 과제가 쉬워 방식을 가르지 못한다"
    lost = [a for a, s in by.items() if s["C"] <= s["B"] - 2 or s["ratio"] > 2]
    if len(lost) == len(by):
        return "stop", "두 에이전트 모두에서 C가 크게 졌다"
    if lost:
        return f"expand_except:{lost[0]}", f"{lost[0]}에서만 C가 크게 졌다: 나머지만 더 돌린다"
    if total["C"] <= total["B"] - 2:
        return "stop", f"합계에서 C {total['C']}개, B {total['B']}개"
    return "expand", "C가 가망 있다: 3회까지 늘린다"


def _final(by: dict, dropped: str | None) -> tuple[str, str]:
    total = {m: sum(s[m] for s in by.values()) for m in METHODS}
    if total["A"] >= total["B"]:
        return "undetermined", "A가 B만큼 끝내 과제가 방식을 가르지 못했다"
    fits = {a: _diff_pp(s) >= -10 and s["ratio"] <= 1.5 for a, s in by.items()}
    lost = [a for a, s in by.items() if _diff_pp(s) < -20 or s["ratio"] > 1.5]
    if dropped:
        return (f"build_except:{dropped}", f"{dropped}는 B를 쓰고 Folio는 장부만 맡는다") if all(fits.values()) else ("do_not_build", "남은 에이전트도 합격선에 못 미쳤다")
    if len(lost) == 1 and all(ok for a, ok in fits.items() if a != lost[0]):
        return f"build_except:{lost[0]}", f"{lost[0]}는 B를 쓰고 Folio는 장부만 맡는다"
    n = sum(s["n"] for s in by.values())
    if round((total["C"] - total["B"]) * 100 / n, 4) >= -10 and all(s["ratio"] <= 1.5 for s in by.values()):
        return "build", "완료율이 비슷하고 토큰이 1.5배 이하다"
    return "do_not_build", "합격선에 못 미쳤다"


def judge_all(rows: list[dict]) -> tuple[dict, dict]:
    """(1회차 판정, 지금까지의 판정). 1회차가 한 에이전트를 뺐으면 마지막 판정에 그대로 넘긴다."""
    first = verdict([r for r in rows if r["round"] == 1], "round1")
    if all(r["round"] == 1 for r in rows):
        return first, first
    return first, verdict(rows, "final", dropped_by(first))


def dropped_by(first: dict) -> str | None:
    kind, _, agent = first["decision"].partition(":")
    return agent if kind == "expand_except" else None


def table(rows: list[dict]) -> str:
    out = ["| 에이전트 | 방식 | 완료 | 토큰 |", "|---|---|---:|---:|"]
    for a in AGENTS:
        for m in METHODS:
            g = [r for r in rows if r["agent"] == a and r["method"] == m]
            out.append(f"| {a} | {m} | {sum(r['passed'] for r in g)}/{len(g)} | {sum(r['tokens']['total'] for r in g):,} |")
    return "\n".join(out)


def verdict(rows: list[dict], stage: str, dropped_agent: str | None = None) -> dict:
    have = [(r["round"], r["task"], r["agent"], r["method"]) for r in rows]
    want = _expected(stage, dropped_agent)
    zero = [r["run_id"] for r in rows if r["tokens"]["total"] <= 0]
    if set(have) != want or len(have) != len(want) or zero:
        return {"decision": "incomplete", "reasons": [f"빠짐 {len(want - set(have))}칸, 남는 것 {len(have) - len(want & set(have))}칸, 토큰 0 {zero}"], "variants": {}, "by_agent": {}, "pooled_diff_pp": None}
    used = [r for r in rows if r["agent"] != dropped_agent] if stage == "final" else rows
    decide = (lambda by: _round1(by)) if stage == "round1" else (lambda by: _final(by, dropped_agent))
    by = _by_agent(used, False)
    decision, reason = decide(by)
    variants = {
        "as_is": decision,
        "judge_estimate": decide(_by_agent(used, True))[0],
        "without_crash": decide(_by_agent([r for r in used if r["kind"] != "no_reply"], False))[0],
    }
    reasons = [reason]
    if len(set(variants.values())) > 1:
        reasons.append(f"계산 방식에 따라 갈린다: {variants}")
        if stage == "final":
            decision = "undetermined"
    n = sum(s["n"] for s in by.values())
    return {"decision": decision, "reasons": reasons, "variants": variants, "by_agent": by, "pooled_diff_pp": round(sum(s["C"] - s["B"] for s in by.values()) * 100 / n, 1)}
