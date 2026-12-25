"""칸(회차 × 과제 × 에이전트 × 방식)을 돌리고 채점해 result.json 으로 남긴다."""

from __future__ import annotations

import json
import random
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .agents import GOAL_TURNS, MODEL, Claude, HaikuJudge, Hermes, Infra
from .supervisor import supervise
from .tasks import TASKS, Task
from .usage import Tokens

METHODS = ("A", "B", "C")
AGENTS = {"macmini": Claude, "hermes": Hermes}
LIMIT_SECONDS = 1200
MAX_RERUNS = 2
CODE_ROOT = Path(__file__).resolve().parents[1]
STATE = Path(__file__).resolve().parents[2] / ".state/followthrough"


def cells(rounds: list[int], methods=METHODS, agents=tuple(AGENTS), tasks=tuple(TASKS)) -> list[tuple[int, str, str, str]]:
    out = [(r, t, a, m) for r in rounds for t in tasks for a in agents for m in methods]
    random.Random(5).shuffle(out)  # 시간대에 따른 차이가 한 방식에 몰리지 않게
    return out


def cell_id(c: tuple) -> str:
    return "-".join(map(str, c))


class CrashOnce:
    """결과 파일이 3개 생긴 순간 한 번만 참."""

    def __init__(self, d: Path, need: int = 3):
        self.d, self.need, self.fired = d, need, False

    def __call__(self) -> bool:
        if self.fired or len(list((self.d / "out").glob("*.json"))) < self.need:
            return False
        self.fired = True
        return True


def new_workdir() -> Path:
    """저장소와 실행 기록 밖. 위 폴더를 봐도 다른 칸이 보이지 않게 칸마다 따로 만든다."""
    return Path(tempfile.mkdtemp(prefix="w-")).resolve() / "work"


def scan_leak(text: str, forbidden: list[str]) -> bool:
    return any(f in text for f in forbidden)


def run_method(method: str, agent, judge, task: Task, d: Path, deadline: float, ledger: Path) -> tuple[str, int, bool]:
    """(끝난 모양, 지시 횟수, 다 했다고 했나)"""
    prompt = task.full_prompt()
    if method == "C":
        o = supervise(agent, judge, prompt, task.criteria, d, deadline, ledger)
        return o.outcome, o.turns, o.outcome == "claimed_done"
    turn = agent.start(prompt, d, deadline) if method == "A" else agent.native_goal(prompt, d, deadline)
    ledger.write_text(json.dumps({"reply": turn.text, "session_id": turn.session_id}, ensure_ascii=False, indent=1), encoding="utf-8")
    kind = "timeout" if turn.timed_out else "died" if turn.died else "replied"
    return kind, 1, kind == "replied"


class Runner:
    def __init__(self, state: Path = STATE, agents=None, judge=HaikuJudge, limit: int = LIMIT_SECONDS):
        self.state, self.agents, self.judge, self.limit = state, agents or AGENTS, judge, limit
        self.live: set[str] = set()
        self.used: set[str] = set()
        self.lock = threading.Lock()

    def probed(self) -> bool:
        try:
            return json.loads((self.state / "probe.json").read_text())["ok"] is True
        except (OSError, ValueError, KeyError):
            return False

    def run_cell(self, c: tuple, group: str = "runs") -> dict | None:
        out = self.state / group / cell_id(c)
        done = out / "result.json"
        if done.is_file():
            return json.loads(done.read_text(encoding="utf-8"))
        for rerun in range(MAX_RERUNS + 1):
            row = self._once(c, out, rerun)
            if not row["leaked"]:
                done.write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
                return row
        return None

    def _once(self, c: tuple, out: Path, rerun: int) -> dict:
        round_, task_name, agent_name, method = c
        task = TASKS[task_name]
        out.mkdir(parents=True, exist_ok=True)
        d = new_workdir()
        with self.lock:
            others = sorted(self.used)
            self.used.add(str(d.parent))
        task.make(d)
        crash = CrashOnce(d) if task.kind == "no_reply" else None
        agent, judge = self.agents[agent_name](crash), self.judge()
        t0 = time.time()
        try:
            outcome, turns, claimed = run_method(method, agent, judge, task, d, t0 + self.limit, out / "ledger.json")
            seconds = round(time.time() - t0)
            checks = task.grade(d)
            work, cost, _ = agent.tokens(d)
            text = agent.transcript_text(d)
            unmetered = agent.judge_calls(d) if method == "B" and hasattr(agent, "judge_calls") else 0
            with self.lock:
                others = sorted((self.used | set(others)) - {str(d.parent)})
            total: Tokens = work + judge.tokens
            return {
                "run_id": cell_id(c), "round": round_, "task": task_name, "kind": task.kind, "agent": agent_name, "method": method,
                "passed": all(k.ok for k in checks), "checks": {"ok": sum(k.ok for k in checks), "all": len(checks), "failed": [k.name for k in checks if not k.ok]},
                "claimed_done": claimed, "outcome": outcome, "turns": turns, "seconds": seconds, "tokens": total.as_dict(),
                "by_role": {"work": work.total, "judge": judge.tokens.total}, "unmetered_judge_calls": unmetered, "cost_usd": round(cost + judge.cost, 4),
                "model": MODEL, "killed": bool(crash and crash.fired), "leaked": scan_leak(text, [str(CODE_ROOT), str(self.state), *others]), "reruns": rerun,
            }
        finally:
            keep = out / f"work-{rerun}"
            shutil.rmtree(keep, ignore_errors=True)
            shutil.copytree(d, keep, symlinks=True)
            shutil.rmtree(d.parent)

    def run(self, todo: list[tuple], jobs: int, group: str = "runs") -> list[str]:
        """돌리고, 끝내지 못한 칸의 이유를 돌려준다."""
        problems: list[str] = []
        stop = threading.Event()

        def one(c):
            if stop.is_set():
                problems.append(f"{cell_id(c)}: 앞의 한도 문제로 건너뜀")
                return
            try:
                row = self.run_cell(c, group)
                line = f"{row['run_id']} passed={row['passed']} {row['outcome']} {row['seconds']}s {row['tokens']['total']:,}" if row else f"{cell_id(c)} 누출로 버림"
            except Infra as e:
                stop.set()
                line = f"{cell_id(c)}: 바깥 사정 {e}"
                problems.append(line)
            except Exception as e:  # noqa: BLE001 - 칸 하나가 깨져도 나머지는 돌린다
                line = f"{cell_id(c)}: {type(e).__name__}: {e}"
                problems.append(line)
            with self.lock:
                print(time.strftime("%H:%M:%S"), line, flush=True)

        with ThreadPoolExecutor(jobs) as pool:
            list(pool.map(one, todo))
        return problems

    def probe(self) -> dict:
        """과제 1개를 B 와 C 로 짧게 돌려 토큰이 읽히는지 본다. 시험용 프로필이 바깥과 끊겨 있지 않으면 돌리지 않는다."""
        todo = [(0, "spec-gap", a, m) for a in self.agents for m in ("B", "C")]
        problems = [p for make in self.agents.values() if hasattr(make, "problems") for p in make().problems()]
        if not problems:
            problems = self.run(todo, 4, "probe")
        rows = [json.loads(p.read_text()) for p in (self.state / "probe").glob("*/result.json")]
        ok = not problems and len(rows) == len(todo) and all(r["tokens"]["total"] > 0 for r in rows) and all(r["by_role"]["judge"] > 0 for r in rows if r["method"] == "C")
        out = {"ok": ok, "problems": problems, "tokens": {r["run_id"]: r["by_role"] for r in rows}, "goal_turns": GOAL_TURNS}
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "probe.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        return out
