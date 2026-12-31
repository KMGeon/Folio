"""OmniMemEval 결과 폴더 여러 개 → 비교 표 (markdown) + JSON.

    python3 bench/scripts/summarize.py --out bench/results/locomo-2026-12-21 \
        Folio=folio-full1 "Folio (dream+evidence)=folio-full1-dreamev" Hindsight=hindsight-full1 ...

    python3 bench/scripts/summarize.py --bench beam --out bench/results/beam-1m-2026-12-31 Folio=folio-v0230-1m

이름=폴더 (폴더는 $OMNIMEMEVAL_DIR/results/<시험>/ 아래, 기본값 ~/OmniMemEval). 표준 라이브러리만 쓴다.
점수: LoCoMo·LongMemEval 은 맞은 비율, BEAM 은 문항마다 0~1점인 점수의 평균. 모두 100점 만점으로 적는다.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

LOCOMO_CATS = {1: "Multi-Hop", 2: "Temporal", 3: "Open-Domain", 4: "Single-Hop"}
# 시험마다 표에 적는 갈래와 우리말 이름 (순서대로)
LABELS = {
    "locomo": {
        "Single-Hop": "한 번에 찾기(Single-Hop)",
        "Multi-Hop": "여러 개 엮기(Multi-Hop)",
        "Temporal": "시간(Temporal)",
        "Open-Domain": "상식 섞기(Open-Domain)",
    },
    "lme": {
        "single-session-user": "사용자가 한 말",
        "single-session-assistant": "AI가 한 말",
        "single-session-preference": "취향",
        "knowledge-update": "바뀐 사실",
        "multi-session": "여러 대화 엮기",
        "temporal-reasoning": "시간",
    },
    "beam": {
        "information_extraction": "사실 찾기",
        "multi_session_reasoning": "여러 대화 엮기",
        "knowledge_update": "바뀐 사실",
        "temporal_reasoning": "시간",
        "event_ordering": "일어난 순서",
        "contradiction_resolution": "어긋난 말 가려내기",
        "summarization": "요약",
        "preference_following": "취향 따르기",
        "instruction_following": "지시 따르기",
        "abstention": "모른다고 하기",
    },
}


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else 0.0


def score(bench: str, r: dict) -> float:
    if bench == "beam":
        return float(r["nugget_score"])
    return float(all(r["llm_judgments"].values()))


def category(bench: str, r: dict) -> str:
    if bench == "locomo":
        return LOCOMO_CATS[r["category"]]
    return r["dimension" if bench == "beam" else "category"]


def load(bench: str, run_dir: Path) -> dict:
    lib = run_dir.name.split("-")[0]
    judged = json.loads((run_dir / f"{lib}_{bench}_judged.json").read_text())
    rows = [r for v in judged.values() for r in (v if isinstance(v, list) else [v])]
    ok = [r for r in rows if r.get("status") == "success"]

    def acc(rs):
        return round(100 * sum(score(bench, r) for r in rs) / len(rs), 2) if rs else None

    by_cat = {c: acc([r for r in ok if category(bench, r) == c]) for c in LABELS[bench]}
    ans = json.loads((run_dir / "token_usage_answer.json").read_text())["modules"]["ANSWER"]
    search = [r["search_duration_ms"] for r in ok if r.get("search_duration_ms") is not None]
    return {
        "questions": len(rows),
        "scored": len(ok),
        "overall": acc(ok),
        **by_cat,
        # 원 저장소 표와 같은 셈: 답변 단계 입력 토큰 합 / 호출 수
        "context_tokens": round(ans["prompt_tokens"] / ans["call_count"]),
        "answer_model": ans["model"],
        "search_p50_ms": round(pct(search, 0.5)),
        "search_p95_ms": round(pct(search, 0.95)),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", choices=list(LABELS), default="locomo")
    ap.add_argument("--out", required=True)
    ap.add_argument("runs", nargs="+", help="이름=결과폴더")
    a = ap.parse_args()
    base = Path(os.environ.get("OMNIMEMEVAL_DIR", Path.home() / "OmniMemEval")) / "results" / a.bench
    table = {}
    for spec in a.runs:
        name, folder = spec.split("=", 1)
        table[name] = load(a.bench, base / folder) | {"run": folder}
    head = ["시스템", "전체", *LABELS[a.bench].values(), "답변에 넣은 토큰", "검색 p50(ms)", "검색 p95(ms)", "채점 문항"]
    order = ["overall", *LABELS[a.bench], "context_tokens", "search_p50_ms", "search_p95_ms", "scored"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" + "---:|" * (len(head) - 1)]
    for name, r in sorted(table.items(), key=lambda kv: -(kv[1]["overall"] or 0)):
        cells = [f"{r[c]:,}" if isinstance(r[c], int) else (f"{r[c]:.2f}" if isinstance(r[c], float) else "-") for c in order]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(table, ensure_ascii=False, indent=2) + "\n")
    out.with_suffix(".md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
