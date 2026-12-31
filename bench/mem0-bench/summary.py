"""mem0 측정 도구의 결과 폴더 → 비교 표(markdown)와 JSON. 표준 라이브러리만 쓴다.

    python3 bench/mem0-bench/summary.py --out bench/results/mem0-bench-2026-12-31 \\
        locomo=ds-locomo longmemeval=ds-longmemeval beam-1m=ds-beam-1m beam-10m=ds-beam-10m

점수 계산은 도구와 같다: LoCoMo·LongMemEval 은 맞은 비율, BEAM 은 문항마다 0~1점인 점수의 평균. 모두 100점 만점.
<이름>-long 폴더가 있으면 잘린 문항을 다시 푼 점수도 함께 적는다.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path

TOTAL = {"locomo": 1540, "longmemeval": 500, "beam-1m": 700, "beam-10m": 200}
NAMES = {"locomo": "LoCoMo", "longmemeval": "LongMemEval", "beam-1m": "BEAM 1M", "beam-10m": "BEAM 10M"}
# mem0 README 가 적은 점수 (2026-12-31 확인). 답변·채점은 GPT-5, 유료 클라우드판
MEM0 = {"locomo": 92.5, "longmemeval": 94.4, "beam-1m": 64.1, "beam-10m": 48.6}


def read(folder: Path) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(folder.glob("*.json")) if not p.name.startswith("_")]


def score(r: dict) -> float:
    return float(r["cutoff_results"]["top_200"]["score"])


def mean(rows: list[dict]) -> float:
    return round(100 * sum(map(score, rows)) / len(rows), 2)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("runs", nargs="+", metavar="시험=이름")
    args = ap.parse_args()
    root = Path(os.getenv("MEM0_BENCH_DIR") or Path.home() / "memory-benchmarks")

    out, types = {}, []
    lines = [
        "| 시험 | 문항 | Folio | 잘린 답 | 잘린 답을 다시 풀면 | mem0 발표 (GPT-5) | 검색 p50(ms) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for bench, name in (r.split("=", 1) for r in args.runs):
        base = root / "results" / bench.split("-")[0] / f"predicted_{name}"
        rows, long = read(base), read(base.with_name(f"{base.name}-long"))
        if len(rows) != TOTAL[bench]:
            raise SystemExit(f"{bench}: {TOTAL[bench]}문항이어야 하는데 {len(rows)}문항입니다")
        if long and len(long) != len(rows):
            raise SystemExit(f"{bench}: 다시 푼 폴더가 {len(long)}문항입니다")
        calls = [json.loads(line) for line in open(root / "logs" / f"{name}-usage.jsonl")]
        cut = sum(c["finish"] == "length" for c in calls)
        waits = sorted(r["retrieval"]["search_latency_ms"] for r in rows)
        by_type: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            by_type[r.get("category_name") or r["question_type"]].append(r)
        item = {
            "run": name,
            "questions": len(rows),
            "score": mean(rows),
            "cut_answers": cut,
            "empty_answers": sum(not r["cutoff_results"]["top_200"]["generated_answer"].strip() for r in rows),
            "score_rerun_cut": mean(long) if long else None,
            "mem0_published": MEM0[bench],
            "search_p50_ms": round(waits[len(waits) // 2]),
            "by_type": {t: {"questions": len(x), "score": mean(x)} for t, x in sorted(by_type.items())},
            "tokens": {k: sum(c[k] or 0 for c in calls) for k in ("in", "out")},
        }
        out[bench] = item
        again = f"{item['score_rerun_cut']:.2f}" if long else "-"
        lines.append(
            f"| {NAMES[bench]} | {len(rows):,} | {item['score']:.2f} | {cut} | {again} | {MEM0[bench]} | {item['search_p50_ms']:,} |"
        )
        types += ["", f"### {NAMES[bench]}", "", "| 갈래 | 문항 | 점수 |", "|---|---:|---:|"]
        types += [f"| {t} | {v['questions']} | {v['score']:.2f} |" for t, v in item["by_type"].items()]
    text = "\n".join(lines + types) + "\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".md").write_text(text)
    args.out.with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    print(text)


if __name__ == "__main__":
    main()
