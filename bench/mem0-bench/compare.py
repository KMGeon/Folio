"""Folio 와 mem0 오픈소스판의 점수와 검색 시간을 한 표로 만든다. 표준 라이브러리만 쓴다.

    python3 bench/mem0-bench/compare.py --out bench/results/compare-2027-01-01 --latency <latency.py 가 남긴 폴더> md

md 자리는 결과 이름의 앞머리다: results/<시험>/predicted_md-folio-locomo 처럼 <앞머리>-<제품>-<시험> 으로 찾는다.
뒤에 시험 이름을 적으면 그 시험만 담는다. 적지 않으면 네 시험을 모두 담는다.
표는 두 가지다. 앞의 것은 Folio 가 전 문항을 푼 점수 옆에 mem0 가 README 에 발표한 값을 적는다.
뒤의 것은 mem0 오픈소스판도 돌린 시험에서 두 제품이 모두 푼 문항끼리만 견준다. 검색 시간 파일이 없는 시험은 돌리지 않은 것으로 본다.
점수 계산은 summary.py 와 같다.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path

from summary import MEM0, NAMES, TOTAL, mean, score

SHORT = {"locomo": "locomo", "longmemeval": "lme", "beam-1m": "beam-1m", "beam-10m": "beam-10m"}
PRODUCTS = {"folio": "Folio", "mem0-oss": "mem0"}
# mem0 README 의 Latency p50 (2027-01-01 확인)
MEM0_P50 = {"locomo": 0.88, "longmemeval": 1.09, "beam-1m": 1.00, "beam-10m": 1.05}


def load(folder: Path) -> dict[str, dict]:
    rows = {p.name: json.loads(p.read_text()) for p in sorted(folder.glob("*.json")) if p.name[0] != "_"}
    for name, r in rows.items():
        c = r["cutoff_results"]["top_200"]
        if c["generated_answer"] and not all(n["reason"] for n in c.get("nugget_scores") or [c]):
            raise SystemExit(f"{folder / name}: 채점이 오류로 끝나 0점이 됐습니다. 이 파일을 치우고 다시 풀어 주세요")
    return rows


def empty(r: dict) -> bool:
    return not r["cutoff_results"]["top_200"]["generated_answer"].strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--latency", type=Path, required=True)
    ap.add_argument("prefix")
    ap.add_argument("benches", nargs="*", default=list(SHORT))
    args = ap.parse_args()
    root = Path(os.getenv("MEM0_BENCH_DIR") or Path.home() / "memory-benchmarks")
    full: dict[str, dict] = {}
    for bench in args.benches:
        name = f"{args.prefix}-folio-{SHORT[bench]}"
        rows = list(load(root / "results" / bench.split("-")[0] / f"predicted_{name}").values())
        if len(rows) != TOTAL[bench]:
            raise SystemExit(f"{name}: {TOTAL[bench]}문항이어야 하는데 {len(rows)}문항입니다")
        speed = json.loads((args.latency / f"{name}.json").read_text())
        full[bench] = {
            "questions": len(rows), "score": mean(rows), "empty_answers": sum(map(empty, rows)), "mem0_published": MEM0[bench],
            "search_ms": {k: speed[f"{k}_ms"] for k in ("p50", "p90", "p95")}, "mem0_published_p50_s": MEM0_P50[bench],
        }
    out: dict[str, dict] = {}
    for bench in (b for b in args.benches if (args.latency / f"{args.prefix}-mem0-oss-{SHORT[b]}.json").exists()):
        names = {p: f"{args.prefix}-{p}-{SHORT[bench]}" for p in PRODUCTS}
        folder = {p: root / "results" / bench.split("-")[0] / f"predicted_{n}" for p, n in names.items()}
        rows = {p: load(f) for p, f in folder.items()}
        long = {p: load(f.with_name(f"{f.name}-long")) for p, f in folder.items()}
        both = sorted(set.intersection(*(set(r) for r in rows.values())))
        answered = [q for q in both if not any(empty(r[q]) for r in rows.values())]
        rerun = all(q in r for r in long.values() for q in both)
        wins = [sum(score(rows[a][q]) > score(rows[b][q]) for q in both) for a, b in (("folio", "mem0-oss"), ("mem0-oss", "folio"))]
        out[bench] = {"questions": len(both), "of": TOTAL[bench], "both_answered": len(answered), "higher": dict(zip(PRODUCTS, wins, strict=True)), "products": {}}
        for p, name in names.items():
            types: dict[str, list[dict]] = defaultdict(list)
            for q in both:
                types[rows[p][q].get("category_name") or rows[p][q]["question_type"]].append(rows[p][q])
            calls = [json.loads(line) for line in open(root / "logs" / f"{name}-usage.jsonl")]
            read = [c["in"] for c in calls if c["kind"] == "text" and c["in"]]
            speed = json.loads((args.latency / f"{name}.json").read_text())
            out[bench]["products"][p] = {
                "score": mean([rows[p][q] for q in both]),
                "empty_answers": sum(empty(rows[p][q]) for q in both),
                "score_both_answered": mean([rows[p][q] for q in answered]),
                "score_rerun_cut": mean([long[p][q] for q in both]) if rerun else None,
                "answer_input_tokens": round(sum(read) / len(read)),
                "search_ms": {k: speed[f"{k}_ms"] for k in ("p50", "p90", "p95")},
                "search_samples": speed["n"],
                "by_type": {t: {"questions": len(x), "score": mean(x)} for t, x in sorted(types.items())},
            }

    def table(head: list[str], row) -> list[str]:
        cols = ["시험", *head]
        return ["| " + " | ".join(cols) + " |", "|---|" + "---:|" * len(head), *("| " + " | ".join([NAMES[b], *row(v, v["products"]["folio"], v["products"]["mem0-oss"])]) + " |" for b, v in out.items()), ""]

    lines = ["### 네 시험: Folio 와 mem0 발표 점수", "", "| 시험 | 문항 | Folio 점수 | mem0 발표 점수 | Folio P50 | Folio P95 | mem0 발표 P50 |", "|---|" + "---:|" * 6]
    for b, x in full.items():
        ms = x["search_ms"]
        lines.append(f"| {NAMES[b]} | {x['questions']:,} | {x['score']:.2f} | {MEM0[b]} | {ms['p50'] / 1000:.2f}초 | {ms['p95'] / 1000:.2f}초 | {MEM0_P50[b]:.2f}초 |")
    lines += ["", "### 같은 모델, 같은 문항: Folio 와 mem0 오픈소스판", ""]
    lines += table(
        ["견준 문항", "Folio 점수", "mem0 점수", "Folio P50", "mem0 P50", "Folio P95", "mem0 P95"],
        lambda v, f, m: [
            f"{v['questions']:,} / {v['of']:,}", f"{f['score']:.2f}", f"{m['score']:.2f}",
            *(f"{x['search_ms'][q] / 1000:.2f}초" for q in ("p50", "p95") for x in (f, m)),
        ],
    )
    lines += ["### 답이 토큰 제한에서 잘린 문항의 영향", ""]
    lines += table(
        ["Folio 빈 답", "mem0 빈 답", "둘 다 답한 문항", "Folio", "mem0", "Folio 다시 풀면", "mem0 다시 풀면"],
        lambda v, f, m: [
            str(f["empty_answers"]), str(m["empty_answers"]), f"{v['both_answered']:,}", f"{f['score_both_answered']:.2f}", f"{m['score_both_answered']:.2f}",
            *("-" if x["score_rerun_cut"] is None else f"{x['score_rerun_cut']:.2f}" for x in (f, m)),
        ],
    )
    lines += ["### 답할 때 읽은 토큰과 P90", ""]
    lines += table(
        ["Folio 토큰", "mem0 토큰", "Folio P90", "mem0 P90"],
        lambda v, f, m: [f"{x['answer_input_tokens']:,}" for x in (f, m)] + [f"{x['search_ms']['p90'] / 1000:.2f}초" for x in (f, m)],
    )
    for bench, v in out.items():
        f, m = (v["products"][p]["by_type"] for p in PRODUCTS)
        lines += [f"### {NAMES[bench]} 갈래별 점수", "", "| 갈래 | 문항 | Folio | mem0 |", "|---|---:|---:|---:|"]
        lines += [f"| {t} | {x['questions']} | {x['score']:.2f} | {m[t]['score']:.2f} |" for t, x in f.items()] + [""]
    args.out.with_suffix(".md").write_text("\n".join(lines).rstrip() + "\n")
    args.out.with_suffix(".json").write_text(json.dumps({"all": full, "same_questions": out}, ensure_ascii=False, indent=2) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
