"""답이나 채점이 토큰 제한에서 잘린 문항만 더 큰 제한으로 다시 풀고 채점한다. 검색 결과는 저장된 것을 그대로 쓴다.

run.sh 가 부른다: bench/mem0-bench/run.sh <시험> <이름> --rerun-cut
처음 결과는 그대로 두고 results/<시험>/predicted_<이름>-long/ 에 전체 문항을 따로 남긴다.
새 이름을 넷째로 주면, 저장된 검색 결과로 모든 문항을 다시 답하고 채점해 그 이름으로 남긴다.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import logging
import os
import shutil
import sys
from pathlib import Path

from benchmarks.common.llm_client import LLMClient


class Saved:
    """저장된 검색 결과를 돌려주는 자리 채움. BEAM 은 저장된 결과로 다시 채점하는 길이 도구에 없다."""

    def __init__(self, rows: list[dict]):
        self.rows = rows

    async def search(self, *_: object, **__: object) -> list[dict]:
        return self.rows


def was_cut(result: dict, prompts: list[str]) -> bool:
    """잘린 호출의 지시문에 이 문항의 질문과 찾은 기억이 모두 들어 있으면 이 문항이다. 답이나 채점이 비어도 다시 푼다."""
    done = result["cutoff_results"]["top_200"]
    if not done["generated_answer"].strip() or not done.get("judge_raw", "-").strip():
        return True
    rows = result["retrieval"]["search_results"]
    first = rows[0]["memory"][:300] if rows else ""
    return any(result["question"] in p and first in p for p in prompts)


async def main(bench: str, name: str, model: str, new_name: str = "") -> None:
    run = importlib.import_module(f"benchmarks.{bench}.run")
    src = Path(f"results/{bench}/predicted_{name}")
    dst = src.with_name(f"predicted_{new_name}" if new_name else f"{src.name}-long")
    dst.mkdir(exist_ok=True)
    prompts = [r["prompt"] for r in map(json.loads, open(f"logs/{name}-usage.jsonl")) if r.get("prompt")]
    llm = LLMClient(model=model, provider="openai")
    locomo = json.load(open("datasets/locomo/locomo10.json")) if bench == "locomo" else None
    gate = asyncio.Semaphore(int(os.getenv("WORKERS", "8")))

    async def solve(path: Path, result: dict) -> None:
        async with gate:
            if bench == "beam":
                fresh = await run.process_question(
                    question_data=result,
                    qi=0,
                    chat_size=result["chat_size"],
                    conv_idx=result["conversation_idx"],
                    user_id=result["user_id"],
                    mem0=Saved(result["retrieval"]["search_results"]),
                    answerer=llm,
                    judge_llm=llm,
                    cutoffs=[200],
                    top_k=200,
                    predict_only=False,
                    logger=logging.getLogger("rerun"),
                )
                result["cutoff_results"] = fresh["cutoff_results"]
            elif bench == "longmemeval":
                await run.apply_longmemeval_answerer_judge_to_saved_result(result, llm, llm, [200])
            else:
                conv, qi = (int(x) for x in path.stem.removeprefix("conv").split("_q"))
                await run.apply_locomo_judge_to_saved_result(result, locomo[conv]["qa"][qi], conv, llm, llm, [200], None)
        (dst / path.name).write_text(json.dumps(result, ensure_ascii=False, indent=2))

    jobs = []
    for path in sorted(src.glob("*.json")):
        if path.name.startswith("_") or (dst / path.name).exists():
            continue
        result = json.loads(path.read_text())
        if new_name or was_cut(result, prompts):
            jobs.append(solve(path, result))
        else:
            shutil.copy(path, dst / path.name)
    print(f"{name}: 다시 푸는 문항 {len(jobs)}개", flush=True)
    await asyncio.gather(*jobs)


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:5]))
