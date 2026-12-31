"""Folio 와 mem0 오픈소스판의 점수와 검색 시간을 한 표로 만든다. 표준 라이브러리만 쓴다.

    python3 bench/mem0-bench/compare.py --out bench/results/compare-2026-12-31 --latency <latency.py 가 남긴 폴더> md

md 자리는 결과 이름의 앞머리다: results/<시험>/predicted_md-folio-locomo 처럼 <앞머리>-<제품>-<시험> 으로 찾는다.
뒤에 시험 이름을 적으면 그 시험만 담는다. 적지 않으면 LoCoMo · LongMemEval · BEAM 1M 이다.
점수 계산은 summary.py 와 같다.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path

from summary import NAMES, TOTAL, mean, read

SHORT = {"locomo": "locomo", "longmemeval": "lme", "beam-1m": "beam-1m", "beam-10m": "beam-10m"}
PRODUCTS = {"folio": "Folio", "mem0-oss": "mem0 (오픈소스판)"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--latency", type=Path, required=True)
    ap.add_argument("prefix")
    ap.add_argument("benches", nargs="*", default=["locomo", "longmemeval", "beam-1m"])
    args = ap.parse_args()
    root = Path(os.getenv("MEM0_BENCH_DIR") or Path.home() / "memory-benchmarks")
    out: dict[str, dict] = {}
    for bench, short in ((b, SHORT[b]) for b in args.benches):
        out[bench] = {}
        for product in PRODUCTS:
            name = f"{args.prefix}-{product}-{short}"
            folder = root / "results" / bench.split("-")[0] / f"predicted_{name}"
            rows, long = read(folder), read(folder.with_name(f"{folder.name}-long"))
            if len(rows) != TOTAL[bench]:
                raise SystemExit(f"{name}: {TOTAL[bench]}문항이어야 하는데 {len(rows)}문항입니다")
            if len(long) != len(rows):
                raise SystemExit(f"{name}: 잘린 문항을 먼저 다시 풀어 주세요 ({len(long)}문항)")
            for p in [*folder.glob("*.json"), *folder.with_name(f"{folder.name}-long").glob("*.json")]:
                for c in () if p.name[0] == "_" else json.loads(p.read_text())["cutoff_results"].values():
                    if c["generated_answer"] and not all(n["reason"] for n in c.get("nugget_scores") or [c]):
                        raise SystemExit(f"{p}: 채점이 오류로 끝나 0점이 됐습니다. 이 파일을 치우고 다시 풀어 주세요")
            calls = [json.loads(line) for line in open(root / "logs" / f"{name}-usage.jsonl")]
            answers = [c["in"] for c in calls if c["kind"] == "text" and c["in"]]
            types: dict[str, list[dict]] = defaultdict(list)
            for r in rows:
                types[r.get("category_name") or r["question_type"]].append(r)
            speed = json.loads((args.latency / f"{name}.json").read_text())
            out[bench][product] = {
                "questions": len(rows),
                "score": mean(rows),
                "score_rerun_cut": mean(long),
                "cut_answers": sum(c["finish"] == "length" for c in calls),
                "no_memory_found": sum(not r["retrieval"]["search_results"] for r in rows),
                "answer_input_tokens": round(sum(answers) / len(answers)),
                "search_ms": {k: speed[f"{k}_ms"] for k in ("p50", "p90", "p95")},
                "search_samples": speed["n"],
                "by_type": {t: {"questions": len(x), "score": mean(x)} for t, x in sorted(types.items())},
            }
    head = "| 시험 | " + " | ".join(PRODUCTS.values()) + " |\n|---|" + "---:|" * len(PRODUCTS)

    def table(title: str, cell) -> list[str]:
        return [f"### {title}", "", head, *(f"| {NAMES[b]} | " + " | ".join(cell(v[p]) for p in PRODUCTS) + " |" for b, v in out.items()), ""]

    lines = table("점수 (100점 만점)", lambda x: f"{x['score']:.2f}")
    lines += table("답이 토큰 제한에서 잘린 문항을 다시 풀면", lambda x: f"{x['score_rerun_cut']:.2f}")
    for q in ("p50", "p90", "p95"):
        lines += table(f"검색 시간 {q.upper()} (초)", lambda x, q=q: f"{x['search_ms'][q] / 1000:.2f}")
    lines += table("답할 때 읽은 토큰 (문항 평균, 지시문 포함)", lambda x: f"{x['answer_input_tokens']:,}")
    for bench, v in out.items():
        lines += [f"### {NAMES[bench]} 갈래별 점수", "", "| 갈래 | 문항 | " + " | ".join(PRODUCTS.values()) + " |", "|---|---:|" + "---:|" * len(PRODUCTS)]
        for t, x in v["folio"]["by_type"].items():
            lines.append(f"| {t} | {x['questions']} | " + " | ".join(f"{v[p]['by_type'][t]['score']:.2f}" for p in PRODUCTS) + " |")
        lines.append("")
    args.out.with_suffix(".md").write_text("\n".join(lines).rstrip() + "\n")
    args.out.with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
