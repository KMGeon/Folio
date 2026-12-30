"""OmniMemEval LoCoMo 결과 폴더 여러 개 → 비교 표 (markdown) + JSON.

    python3 bench/scripts/summarize.py --out bench/results/locomo-2026-12-21 \
        Folio=folio-full1 "Folio (dream+evidence)=folio-full1-dreamev" Hindsight=hindsight-full1 ...

이름=폴더 (폴더는 $OMNIMEMEVAL_DIR/results/locomo/ 아래, 기본값 ~/OmniMemEval). 표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

CATS = {1: "Multi-Hop", 2: "Temporal", 3: "Open-Domain", 4: "Single-Hop"}


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else 0.0


def load(run_dir: Path) -> dict:
    lib = run_dir.name.split("-")[0]
    judged = json.loads((run_dir / f"{lib}_locomo_judged.json").read_text())
    rows = [r for conv in judged.values() for r in conv]
    ok = [r for r in rows if r.get("status") == "success"]

    def acc(rs):
        return round(100 * sum(all(r["llm_judgments"].values()) for r in rs) / len(rs), 2) if rs else None

    by_cat = {name: acc([r for r in ok if r["category"] == c]) for c, name in CATS.items()}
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
    ap.add_argument("--out", required=True)
    ap.add_argument("runs", nargs="+", help="이름=결과폴더")
    a = ap.parse_args()
    base = Path(os.environ.get("OMNIMEMEVAL_DIR", Path.home() / "OmniMemEval")) / "results/locomo"
    table = {}
    for spec in a.runs:
        name, folder = spec.split("=", 1)
        table[name] = load(base / folder) | {"run": folder}
    cols = ["overall", *CATS.values(), "context_tokens", "search_p50_ms", "search_p95_ms", "scored"]
    head = ["시스템", "전체", "한 번에 찾기(Single-Hop)", "여러 개 엮기(Multi-Hop)", "시간(Temporal)", "상식 섞기(Open-Domain)",
            "답변에 넣은 토큰", "검색 p50(ms)", "검색 p95(ms)", "채점 문항"]
    order = ["overall", "Single-Hop", "Multi-Hop", "Temporal", "Open-Domain", "context_tokens", "search_p50_ms", "search_p95_ms", "scored"]
    assert set(order) == set(cols)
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
