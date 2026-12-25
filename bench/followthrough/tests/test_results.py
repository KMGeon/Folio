"""커밋한 결과가 실제 실행 기록과 규칙에 맞는지."""

import contextlib
import io
import json
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import trial
from ft.runner import AGENTS, METHODS
from ft.tasks import TASKS
from ft.verdict import dropped_by, verdict

FILE = Path(__file__).resolve().parents[1] / "results/trial.json"
KEYS = {"run_id", "round", "task", "kind", "agent", "method", "passed", "checks", "claimed_done", "outcome", "turns", "seconds", "tokens", "by_role",
        "unmetered_judge_calls", "cost_usd", "model", "killed", "leaked", "reruns"}


class ResultsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FILE.read_text(encoding="utf-8"))
        cls.rows = cls.data["rows"]
        cls.dropped = dropped_by(cls.data["round1_verdict"])

    def test_both_agents_ran_every_cell(self):
        first = Counter((r["task"], r["agent"], r["method"]) for r in self.rows if r["round"] == 1)
        self.assertEqual(first, Counter({(t, a, m): 1 for t in TASKS for a in AGENTS for m in METHODS}))

    def test_round_sizes(self):
        want = {"expand": 108, "expand_except": 72}.get(self.data["round1_verdict"]["decision"].split(":")[0], 36)
        self.assertEqual(len(self.rows), want)
        self.assertEqual(len({r["run_id"] for r in self.rows}), want)

    def test_verdict_recomputes_from_rows(self):
        self.assertEqual(verdict([r for r in self.rows if r["round"] == 1], "round1"), self.data["round1_verdict"])
        self.assertNotEqual(self.data["round1_verdict"]["decision"], "incomplete")
        if len(self.rows) > 36:
            self.assertEqual(verdict(self.rows, "final", self.dropped), self.data["verdict"])
        else:
            self.assertEqual(self.data["verdict"], self.data["round1_verdict"])

    def test_report_command_gives_the_same_verdict(self):
        """이번처럼 한 에이전트를 뺀 경우까지 report 가 스스로 마지막 판정을 낸다."""
        with tempfile.TemporaryDirectory() as t:
            for r in self.rows:
                (Path(t) / "runs" / r["run_id"]).mkdir(parents=True)
                (Path(t) / "runs" / r["run_id"] / "result.json").write_text(json.dumps(r))
            out = Path(t) / "out.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(trial.main(["report", "--runs", f"{t}/runs", "--out", str(out)]), 0)
            got = json.loads(out.read_text())
        self.assertEqual((got["round1_verdict"], got["verdict"]), (self.data["round1_verdict"], self.data["verdict"]))

    def test_probe_and_calibration_are_recorded(self):
        meta = self.data["meta"]
        self.assertTrue(meta["probe"]["ok"])
        self.assertEqual(len(meta["calibration"]), meta["calibration_runs"])
        self.assertEqual({c["method"] for c in meta["calibration"]}, {"A"})

    def test_rows_are_complete_and_metered(self):
        for r in self.rows:
            self.assertLessEqual(KEYS, set(r))
            self.assertGreater(r["tokens"]["total"], 0)
            self.assertFalse(r["leaked"])
            self.assertEqual(r["passed"], r["checks"]["ok"] == r["checks"]["all"])
        self.assertEqual(len({r["model"] for r in self.rows}), 1)

    def test_task_change_keeps_the_dropped_round(self):
        for p in self.data["previous_attempts"]:
            self.assertEqual(len(p["rows"]), 36)
            self.assertTrue(p["reason"])
        self.assertLessEqual(len(self.data["previous_attempts"]), 1)
        self.assertIsInstance(self.data["meta"]["calibration_runs"], int)

    def test_mailbox_path_was_checked_on_both(self):
        checks = self.data["meta"]["mailbox_check"]
        self.assertEqual({c["agent"] for c in checks}, set(AGENTS))
        for c in checks:
            self.assertIn(c["first_reply"], (True, False))
            if c["first_reply"]:
                self.assertTrue(c["second_sent_as_new"])
                self.assertIn(c["second_reply"], (True, False))
            else:
                self.assertIsNone(c["second_reply"])

    def test_no_private_values(self):
        text = FILE.read_text(encoding="utf-8") + (FILE.parents[1] / "README.md").read_text(encoding="utf-8")
        for pattern in (r"/Users/(?!example)", r"/home/(?!example)", r"\b(?:\d{1,3}\.){3}\d{1,3}\b", r"[\w.+-]+@[\w-]+\.\w+", r"\.ts\.net"):
            self.assertIsNone(re.search(pattern, text), pattern)


if __name__ == "__main__":
    unittest.main()
