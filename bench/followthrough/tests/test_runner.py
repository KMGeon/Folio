import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import trial
from ft import agents as A
from ft import runner as R
from ft.agents import Claude, Hermes, Turn, clean_env, run_process
from ft.tasks import TASKS
from ft.usage import Tokens

from tests.solve import solve


class Spy:
    """모든 과제를 바로 푸는 가짜 에이전트."""

    log: list = []
    leak_first = False

    def __init__(self, crash=None):
        self.crash = crash

    def _do(self, how, prompt, d):
        Spy.log.append((how, prompt, str(d)))
        name = next(n for n, t in TASKS.items() if t.prompt in prompt)
        if name != "letters":
            solve(name, d)
        return Turn("끝냈습니다", "s")

    def start(self, prompt, d, deadline):
        return self._do("start", prompt, d)

    def resume(self, s, prompt, d, deadline):
        Spy.log.append(("resume", prompt, str(d)))
        return Turn("다음에", "s")

    def native_goal(self, prompt, d, deadline):
        return self._do("goal", prompt, d)

    def tokens(self, d):
        return Tokens(100, 10), 0.1, 0

    def transcript_text(self, d):
        if Spy.leak_first:
            Spy.leak_first = False
            return f"cat {R.CODE_ROOT}/ft/tasks.py"
        return "ls"


class SpyJudge:
    def __init__(self):
        self.tokens, self.cost, self.calls = Tokens(), 0.0, 0

    def __call__(self, criteria, reply, digest):
        self.tokens += Tokens(7)
        return json.dumps([{"id": i, "state": "left"} for i in range(1, len(criteria) + 1)])


def runner():
    Spy.log, Spy.leak_first = [], False
    return R.Runner(Path(tempfile.mkdtemp()), {"macmini": Spy, "hermes": Spy}, SpyJudge)


class MethodsTest(unittest.TestCase):
    def test_36_cells(self):
        c = R.cells([1])
        self.assertEqual((len(c), len(set(c))), (36, 36))
        self.assertEqual(set(Counter((a, m) for _, _, a, m in c).values()), {6})
        self.assertEqual({m for *_, m in c}, {"A", "B", "C"})
        self.assertEqual({a for _, _, a, _ in c}, {"macmini", "hermes"})

    def test_a_asks_once_b_uses_native_goal_c_supervises(self):
        for method, want in (("A", ["start"]), ("B", ["goal"]), ("C", ["start", "resume", "resume", "resume"])):
            r = runner()
            row = r.run_cell((1, "letters", "macmini", method))
            self.assertEqual([x[0] for x in Spy.log], want, method)
            self.assertFalse(row["passed"])

    def test_same_prompt_with_every_criterion(self):
        seen = set()
        for method in "ABC":
            r = runner()
            r.run_cell((1, "spec-gap", "hermes", method))
            seen.add(Spy.log[0][1])
        self.assertEqual(seen, {TASKS["spec-gap"].full_prompt()})

    def test_native_goal_commands(self):
        got = []
        with mock.patch.object(Claude, "_run", lambda self, prompt, *a: got.append(prompt)):
            Claude().native_goal("일", Path("/tmp"), 0)
        self.assertEqual(got, ["/goal 일"])
        cmd = Hermes().card_command("일", Path("/tmp/x"))
        self.assertIn("--goal", cmd)
        self.assertEqual(cmd[cmd.index("--goal-max-turns") + 1], "10")

    def test_same_model_everywhere(self):
        for cmd in (Claude().command("p", "s", False), Claude().command("p", "s", True), Hermes().command("p", Path("/x"), None), Hermes().command("p", Path("/x"), "s"), Hermes().card_command("p", Path("/x"))):
            flag = "--model" if "--model" in cmd else "-m"
            self.assertEqual(cmd[cmd.index(flag) + 1], A.MODEL)

    def test_tokens_include_the_judge(self):
        row = runner().run_cell((1, "letters", "macmini", "C"))
        self.assertEqual(row["by_role"], {"work": 110, "judge": 28})
        self.assertEqual(row["tokens"]["total"], 138)

    def test_finished_cells_are_not_run_again(self):
        r = runner()
        r.run_cell((1, "spec-gap", "macmini", "A"))
        r.run_cell((1, "spec-gap", "macmini", "A"))
        self.assertEqual(len(Spy.log), 1)


class ProbeGateTest(unittest.TestCase):
    def test_run_refuses_without_probe(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(trial, "Runner", lambda: R.Runner(Path(t))), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(trial.main(["run"]), 2)
            (Path(t) / "probe.json").write_text('{"ok": false}')
            self.assertEqual(trial.main(["run"]), 2)

    def test_probe_fails_on_zero_tokens(self):
        r = runner()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(r.probe()["ok"])
            r = runner()
            with mock.patch.object(Spy, "tokens", lambda self, d: (Tokens(), 0.0, 0)):
                self.assertFalse(r.probe()["ok"])
        self.assertFalse(r.probed())


class IsolationTest(unittest.TestCase):
    def test_claude_runs_without_user_hooks_or_mcp(self):
        cmd = Claude().command("p", "s", False)
        self.assertEqual(cmd[cmd.index("--setting-sources") + 1], "project")
        self.assertIn("--strict-mcp-config", cmd)

    def test_hermes_never_uses_the_real_bot(self):
        with self.assertRaises(ValueError):
            Hermes(profile="default")
        for cmd in (Hermes().command("p", Path("/x"), None), Hermes().card_command("p", Path("/x"))):
            self.assertIn("fttrial", cmd)
        cmd = Hermes().command("p", Path("/x"), None)
        self.assertEqual(cmd[cmd.index("-t") + 1], "terminal,file")

    def test_profile_must_be_cut_off(self):
        good = ("plugins:\n  entries:\n    hyperfocus:\n      max_continues_per_message: 0\nmemory:\n  memory_enabled: false\n\n  user_profile_enabled: false\n"
                "platform_toolsets:\n  cli: [terminal, file]\nmcp_servers:\n  inbox:\n    command: x\n    enabled: false\n  other:\n    enabled: false\n")
        self.assertEqual(A.profile_problems(good), [])
        for a, b in (("memory_enabled: false", "memory_enabled: true"), ("[terminal, file]", "[hermes-cli]"), ("message: 0", "message: 1"), ("x\n    enabled: false", "x\n    enabled: true"), ("x\n    enabled: false", "x")):
            self.assertEqual(len(A.profile_problems(good.replace(a, b, 1))), 1, b)

    def test_probe_stops_on_an_open_profile(self):
        r = runner()
        with mock.patch.object(Spy, "problems", lambda self: ["기억이 켜짐"], create=True):
            self.assertFalse(r.probe()["ok"])
        self.assertEqual(Spy.log, [])

    def test_nothing_is_sent_to_the_inbox(self):
        for f in (R.CODE_ROOT / "ft").glob("*.py"):
            self.assertNotIn("inbox", f.read_text(), f.name)


class WorkerCannotSeeAnswersTest(unittest.TestCase):
    def test_workdir_is_outside_and_unique(self):
        a, b = R.new_workdir(), R.new_workdir()
        self.assertNotEqual(a.parent, b.parent)
        for d in (a, b):
            self.assertFalse(d.is_relative_to(R.CODE_ROOT.parents[1]))
            self.assertFalse(d.is_relative_to(R.STATE))

    def test_prompt_and_env_do_not_name_our_folders(self):
        with mock.patch.dict(os.environ, {"FT_ROOT": str(R.CODE_ROOT), "PYTHONPATH": str(R.CODE_ROOT), "OLDPWD": str(R.CODE_ROOT)}):
            env = clean_env()
        r = runner()
        for m in "AC":
            r.run_cell((1, "letters", "macmini", m))
        for text in (*env.values(), *(p for _, p, _ in Spy.log)):
            self.assertNotIn(str(R.CODE_ROOT), text)
            self.assertNotIn(str(r.state), text)

    def test_leaked_cell_is_run_again(self):
        r = runner()
        Spy.leak_first = True
        row = r.run_cell((1, "spec-gap", "macmini", "A"))
        self.assertEqual((row["leaked"], row["reruns"], len(Spy.log)), (False, 1, 2))

    def test_looking_into_another_cell_is_a_leak(self):
        self.assertTrue(R.scan_leak("ls /private/tmp/w-abc/work", ["/private/tmp/w-abc"]))
        self.assertFalse(R.scan_leak("ls /private/tmp/w-me/work", ["/private/tmp/w-abc"]))


class CrashTest(unittest.TestCase):
    def test_fires_once_at_three_files(self):
        d = Path(tempfile.mkdtemp())
        (d / "out").mkdir()
        c = R.CrashOnce(d)
        for i in range(2):
            (d / f"out/{i}.json").write_text("{}")
        self.assertFalse(c())
        (d / "out/2.json").write_text("{}")
        self.assertEqual([c(), c()], [True, False])

    def test_kills_the_worker_process(self):
        t0 = time.time()
        code, _, _, why = run_process([sys.executable, "-c", "import time; time.sleep(30)"], Path("/tmp"), t0 + 20, lambda: time.time() - t0 > 0.5)
        self.assertEqual(why, "killed")
        self.assertLess(time.time() - t0, 5)

    def test_board_crash_kills_only_the_worker(self):
        worker = subprocess.Popen(["sleep", "30"])
        board = subprocess.Popen(["sleep", "30"])
        try:
            A.kill_worker(worker.pid)
            self.assertNotEqual(worker.wait(5), 0)
            self.assertIsNone(board.poll())
        finally:
            board.kill()
            board.wait()

    def test_board_flow_leaves_recovery_to_the_board(self):
        """끊긴 뒤 작업 판이 새 일꾼을 붙이면 그 결과를 받는다. 실행기는 다시 시키지 않는다."""
        steps = [[("running", 111, None, "", "")], [("ready", 111, 5, "", "crashed")], [("ready", 111, 5, "", ""), ("running", 222, None, "", "")], [("done", 222, 9, "끝", "")]]
        killed, sent = [], []
        h = Hermes(crash=iter([True, False, False]).__next__)
        ok = subprocess.CompletedProcess([], 0, '{"id": "t1"}', "")
        with mock.patch.object(h, "_runs", lambda t: steps.pop(0)), mock.patch.object(h, "_kanban", lambda *a: sent.append(a[0]) or ""), \
                mock.patch.object(h, "_last_session", lambda d: "s"), mock.patch.object(A, "kill_worker", killed.append), \
                mock.patch.object(A.subprocess, "run", return_value=ok) as made, mock.patch.object(A.time, "sleep"):
            turn = h.native_goal("일", Path("/tmp/x"), time.time() + 60)
        self.assertEqual((killed, turn.text, made.call_count), ([111], "끝", 1))
        self.assertEqual(set(sent), {"dispatch"})


if __name__ == "__main__":
    unittest.main()
