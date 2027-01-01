"""검색 시간을 한 문항씩 따로 잰다. 저장과 답변이 모두 끝나고 다른 작업이 없을 때 돌린다.

    python -m benchmarks.common.latency <제품> <시험> <결과 이름> <남길 파일.json> [견줄 결과 이름]

시험마다 같은 씨앗으로 고른 200문항을 쓴다(200개 이하면 전부). 견줄 결과를 적으면 그쪽도 푼 문항에서 고르므로 두 제품에 같은 질문을 묻는다. 처음 10번은 준비 운동이라 세지 않는다.
시간은 요청을 보내고 찾은 기억을 다 받을 때까지다. 질문을 임베딩하는 시간이 들어 있다.
"""

from __future__ import annotations

import asyncio
import json
import random
import sys
import time
from pathlib import Path

from benchmarks.common.clients import CLIENTS


def at(values: list[float], q: float) -> float:
    """순위로 고른 백분위 값. 사이 값을 지어내지 않는다."""
    ordered = sorted(values)
    return ordered[max(0, -(-len(ordered) * q // 100) - 1).__int__()]


async def main(product: str, bench: str, name: str, out: str, other: str | None = None) -> None:
    files = [p for p in sorted(Path(f"results/{bench}/predicted_{name}").glob("*.json")) if p.name[0] != "_"]
    if other:
        files = [p for p in files if (p.parent.with_name(f"predicted_{other}") / p.name).exists()]
    rows = [json.loads(p.read_text()) for p in files]
    rows = random.Random(0).sample(rows, min(200, len(rows)))
    times, empty = [], 0
    async with CLIENTS[product]() as client:
        for i, row in enumerate(rows[:10] + rows):
            start = time.perf_counter()
            found = await client.search(row["retrieval"]["search_query"], row["user_id"], top_k=200)
            if i >= 10:
                times.append((time.perf_counter() - start) * 1000)
                empty += not found
    result = {"product": product, "name": name, "n": len(times), "empty": empty, **{f"p{q}_ms": round(at(times, q)) for q in (50, 90, 95)}}
    Path(out).write_text(json.dumps({**result, "ms": [round(t, 1) for t in times]}, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:6]))
