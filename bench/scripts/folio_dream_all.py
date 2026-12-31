"""LoCoMo 를 넣은 뒤 Folio 드림을 대화(profile)마다 돌린다. 안 읽은 노트가 없어질 때까지.

    uv run --project memory --env-file bench/.env python bench/scripts/folio_dream_all.py [--prefix lm] [--agent locomo] [--jobs 4]

bench/.state/folio.env (folio_up.sh 가 만든다) 를 읽어 같은 임시 DB 에 붙는다.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]


def load_state() -> None:
    for line in (ROOT / "bench/.state/folio.env").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k, v)


def unread(url: str, prefix: str, agent: str | None) -> dict[str, int]:
    sql = """select e.profile, count(*) from memory.memory_episodes e
             where e.profile like %s and (%s::text is null or e.agent = %s) and not exists (
               select 1 from memory.memory_episode_marks m where m.episode_id = e.id and m.outcome in ('used','kept'))
             group by 1 order by 1"""
    with psycopg.connect(url) as c:
        return dict(c.execute(sql, (prefix + "%", agent, agent)).fetchall())


def dream(profile: str) -> tuple[str, int, float]:
    t = time.time()
    r = subprocess.run(
        ["uv", "run", "-q", "--project", str(ROOT / "memory"), "folio-memory-server", "dream", profile],
        capture_output=True, text=True,
    )
    if r.returncode:
        sys.stderr.write(f"[{profile}] dream failed:\n{r.stderr[-2000:]}\n")
    return profile, r.returncode, time.time() - t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="lm")
    ap.add_argument("--agent", help="이 이름표가 붙은 노트의 칸만 (LoCoMo 는 locomo, 나머지 시험은 bench)")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--rounds", type=int, default=5)
    a = ap.parse_args()
    load_state()
    url = os.environ["MEMORY_DATABASE_URL"]
    for rnd in range(1, a.rounds + 1):
        todo = unread(url, a.prefix, a.agent)
        print(f"round {rnd}: {len(todo)} profiles with unread notes {todo}", flush=True)
        if not todo:
            return 0
        with ThreadPoolExecutor(a.jobs) as ex:
            for prof, code, sec in ex.map(dream, todo):
                print(f"  {prof}: exit {code} in {sec:.0f}s", flush=True)
    left = unread(url, a.prefix, a.agent)
    print(f"left unread after {a.rounds} rounds: {left}")
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main())
