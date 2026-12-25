#!/usr/bin/env python3
"""끝까지 시키기 비교 시험. 쓰는 법은 README.md."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ft.runner import AGENTS, METHODS, STATE, Runner, cells  # noqa: E402
from ft.tasks import TASKS  # noqa: E402
from ft.verdict import judge_all, table  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("make", "grade"):
        s = sub.add_parser(name)
        s.add_argument("--task", choices=TASKS, required=True)
        s.add_argument("--dir", type=Path, required=True)
    s = sub.add_parser("probe")
    s.add_argument("--agents", default=",".join(AGENTS))
    s = sub.add_parser("run")
    s.add_argument("--rounds", default="1")
    s.add_argument("--methods", default=",".join(METHODS))
    s.add_argument("--agents", default=",".join(AGENTS))
    s.add_argument("--tasks", default=",".join(TASKS))
    s.add_argument("--jobs", type=int, default=4)
    s.add_argument("--group", default="runs", help="예비 실행은 calibration")
    s = sub.add_parser("report")
    s.add_argument("--runs", type=Path, default=STATE / "runs")
    s.add_argument("--out", type=Path, help="결과 JSON. 이미 있으면 meta 와 previous_attempts 는 그대로 둔다")
    a = p.parse_args(argv)

    if a.cmd == "make":
        try:
            TASKS[a.task].make(a.dir)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
        return 0
    if a.cmd == "grade":
        checks = TASKS[a.task].grade(a.dir)
        ok = all(c.ok for c in checks)
        print(json.dumps({"passed": ok, "checks": [vars(c) for c in checks]}, ensure_ascii=False, indent=1))
        return 0 if ok else 1
    if a.cmd == "probe":
        out = Runner(agents={k: AGENTS[k] for k in a.agents.split(",")}).probe()
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0 if out["ok"] else 1
    if a.cmd == "run":
        runner = Runner()
        if not runner.probed():
            print("먼저 probe 를 통과해야 합니다 (토큰을 못 재면 시험하지 않습니다)", file=sys.stderr)
            return 2
        todo = cells([int(x) for x in a.rounds.split(",")], a.methods.split(","), a.agents.split(","), a.tasks.split(","))
        problems = runner.run(todo, a.jobs, a.group)
        print(json.dumps({"cells": len(todo), "problems": problems}, ensure_ascii=False, indent=1))
        return 1 if problems else 0
    rows = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(a.runs.glob("*/result.json"))]
    first, last = judge_all(rows)
    print(table(rows))
    print(json.dumps(last, ensure_ascii=False, indent=1))
    if a.out:
        old = json.loads(a.out.read_text(encoding="utf-8")) if a.out.is_file() else {}
        data = {"meta": old.get("meta", {}), "rows": rows, "previous_attempts": old.get("previous_attempts", []), "round1_verdict": first, "verdict": last}
        a.out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
