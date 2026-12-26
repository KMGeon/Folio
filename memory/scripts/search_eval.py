"""검색 품질 재기: 정답을 정해 둔 질문 모음으로 /recall 을 불러 1등 맞힘·3등 안 맞힘·MRR 을 잰다.
질문에 `must`가 있으면 답에 필요한 값이 결과 글에 들어 있는지도 센다.

    uv run python scripts/search_eval.py                          # 재정렬 켬/끔 둘 다
    uv run python scripts/search_eval.py --modes rerank --show-misses
    uv run python scripts/search_eval.py --golden 다른/파일.json --json 결과.json

접속은 SDK 설정(~/.config/folio-memory/config.json 또는 FOLIO_MEMORY_* 환경 변수)을 쓴다. 운영 데이터를 읽기만 한다.
질문 모음은 개인 기억 제목이 들어가서 저장소에 두지 않는다. 기본 위치: ~/.config/folio-memory/search-golden.json

질문 모음 모양 (JSON 목록):
    [{"q": "도메인 만료일이랑 갱신 비용", "exp": ["entity/folio-ai-kr-domain"], "kind": "ko"}, ...]
`exp`는 맞는 페이지(type/slug) 목록이고, 그중 하나가 몇 등에 나왔는지로 채점한다. `kind`는 묶어 볼 갈래 이름.
`must`(없어도 된다)는 답하려면 있어야 하는 값의 목록이다: {"q": ..., "exp": [...], "must": ["47초"]}.
맞는 페이지가 1등이어도 그 값이 결과 글 어디에도 없으면 에이전트는 답을 받지 못한다. 위 결과들(TOP_K개)의 글에 값이 모두 있으면 "값 포함"으로 센다.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from folio_memory.client import MemoryClient
from folio_memory.config import config_path

TOP_K = 10


def run(client: MemoryClient, q: str, rerank: bool) -> tuple[list[dict], float]:
    t = time.perf_counter()
    r = client.request("POST", "/api/memory/recall", {"query": q, "top_k": TOP_K, "rerank": rerank}, timeout=60)
    return r["results"], (time.perf_counter() - t) * 1000


def summary(rows: list[dict]) -> dict:
    n = len(rows)
    ranks = [r["rank"] for r in rows]
    asked = [r["contains"] for r in rows if "contains" in r]  # must가 있는 질문만
    return {
        "n": n,
        "hit1": sum(1 for x in ranks if x == 1),
        "hit3": sum(1 for x in ranks if x and x <= 3),
        "mrr": round(sum(1 / x for x in ranks if x) / n, 3) if n else 0.0,
        "p50_ms": round(statistics.median(r["ms"] for r in rows)) if n else 0,
        "contains": f"{sum(asked)}/{len(asked)}" if asked else "-",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--golden", type=Path, default=config_path().with_name("search-golden.json"))
    ap.add_argument("--modes", default="rerank,norerank", help="쉼표로: rerank, norerank")
    ap.add_argument("--show-misses", action="store_true", help="1등을 못 맞힌 질문과 그때의 상위 3개, 값이 결과 글에 없는 질문")
    ap.add_argument("--json", type=Path, help="질문별 결과를 이 파일로")
    a = ap.parse_args()

    gold = json.loads(a.golden.read_text("utf-8"))
    client = MemoryClient()
    modes = [m.strip() for m in a.modes.split(",") if m.strip()]
    rows: dict[str, list[dict]] = {m: [] for m in modes}
    for g in gold:
        for m in modes:
            results, ms = run(client, g["q"], m == "rerank")
            pages = [x.get("page") for x in results]
            rank = next((i + 1 for i, p in enumerate(pages) if p in g["exp"]), None)
            row = {"q": g["q"], "kind": g.get("kind", "-"), "rank": rank, "top": pages[:3], "ms": ms}
            if must := g.get("must"):
                text = "\n".join(x["text"] for x in results)
                row.update(must=must, contains=all(v in text for v in must))
            rows[m].append(row)

    print(f"질문 {len(gold)}개 · {a.golden}")
    with_must = any("contains" in r for m in modes for r in rows[m])  # must가 없는 질문 모음은 표가 예전 그대로다
    print(f"{'방식':<10}{'갈래':<8}{'수':>4}{'1등':>6}{'3등 안':>8}{'MRR':>8}{'p50 ms':>8}" + (f"{'값 포함':>8}" if with_must else ""))
    for m in modes:
        kinds = ["전체", *sorted({r["kind"] for r in rows[m]})]
        for k in kinds:
            s = summary(rows[m] if k == "전체" else [r for r in rows[m] if r["kind"] == k])
            line = f"{m:<10}{k:<8}{s['n']:>4}{s['hit1']:>6}{s['hit3']:>8}{s['mrr']:>8}{s['p50_ms']:>8}"
            print(line + (f"{s['contains']:>10}" if with_must else ""))
    if a.show_misses:
        for m in modes:
            for r in rows[m]:
                if r["rank"] != 1:
                    print(f"[{m}] {r['rank']}등 · {r['q']} → {', '.join(str(p) for p in r['top'])}")
                if r.get("contains") is False:
                    print(f"[{m}] 값 없음 · {r['q']} → {', '.join(r['must'])}")
    if a.json:
        a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
