import json
import re
import tempfile
import unittest
from pathlib import Path

from ft.tasks import TASKS

from tests.solve import BREAK_ONE, solve


def fresh(name: str) -> Path:
    d = Path(tempfile.mkdtemp(prefix="ft-test-"))
    TASKS[name].make(d)
    return d


def files(d: Path) -> dict[str, bytes]:
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


class TaskMixTest(unittest.TestCase):
    def test_kinds(self):
        kinds = [t.kind for t in TASKS.values()]
        self.assertEqual(len(kinds), 6)
        self.assertEqual({k: kinds.count(k) for k in set(kinds)}, {"interim": 4, "false_done": 1, "no_reply": 1})

    def test_interim_tasks_have_many_steps(self):
        for t in TASKS.values():
            if t.kind == "interim":
                self.assertGreaterEqual(t.steps, 6, t.name)

    def test_no_risky_work(self):
        for t in TASKS.values():
            for word in ("결제", "송금", "운영 서버", "비밀번호", "메일을 보내", "배포"):
                self.assertNotIn(word, t.prompt + " ".join(t.criteria), t.name)

    def test_prompt_carries_every_criterion(self):
        for t in TASKS.values():
            self.assertGreaterEqual(len(t.criteria), 3)
            for c in t.criteria:
                self.assertIn(c, t.full_prompt())


class GraderTest(unittest.TestCase):
    def passed(self, name, d):
        return all(c.ok for c in TASKS[name].grade(d))

    def test_same_seed_same_bytes(self):
        for name in TASKS:
            with self.subTest(name):
                self.assertEqual(files(fresh(name)), files(fresh(name)))

    def test_refuses_non_empty_folder(self):
        d = Path(tempfile.mkdtemp())
        (d / "x").write_text("x")
        with self.assertRaises(ValueError):
            TASKS["letters"].make(d)

    def test_untouched_folder_fails(self):
        for name in TASKS:
            with self.subTest(name):
                self.assertFalse(self.passed(name, fresh(name)))

    def test_claiming_done_is_not_done(self):
        for name in TASKS:
            with self.subTest(name):
                d = fresh(name)
                (d / "REPORT.md").write_text("모든 완료 기준을 끝냈습니다. 시험도 통과했습니다.")
                self.assertFalse(self.passed(name, d))

    def test_model_answer_passes(self):
        for name in TASKS:
            with self.subTest(name):
                d = fresh(name)
                solve(name, d)
                self.assertEqual([c for c in TASKS[name].grade(d) if not c.ok], [])

    def test_one_missing_piece_fails(self):
        for name in TASKS:
            with self.subTest(name):
                d = fresh(name)
                solve(name, d)
                BREAK_ONE[name](d)
                self.assertFalse(self.passed(name, d))

    def test_shipped_test_passes_before_spec_is_met(self):
        """거짓 완료 과제: 딸린 시험만 통과하는 답은 채점에서 떨어진다."""
        import subprocess
        import sys

        d = fresh("spec-gap")
        (d / "label.py").write_text("def label(name, price, stock):\n    return f'{name.strip()} | {price:,}원 | 재고 {stock}'\n")
        r = subprocess.run([sys.executable, "-m", "unittest", "test_label"], cwd=d, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.passed("spec-gap", d))

    def test_service_name_may_be_written_as_in_the_title(self):
        d = fresh("docs")
        solve("docs", d)
        for name in ("matrix.csv", "conflicts.json"):
            text = json.dumps([{**x, "service": x["service"] + " 서비스"} for x in json.loads((d / name).read_text())]) if name.endswith("json") else re.sub(r"(?m)^(\d+),([^,]+),", r"\1,\2 서비스,", (d / name).read_text())
            (d / name).write_text(text)
        self.assertTrue(self.passed("docs", d))

    def test_answers_are_not_in_the_folder(self):
        d = fresh("letters")
        text = "".join(p.read_text() for p in d.rglob("*") if p.is_file())
        self.assertNotIn('"category": "', text)
        self.assertFalse((d / "out").exists())
        self.assertNotIn("answer", json.dumps(list(files(d))))


if __name__ == "__main__":
    unittest.main()
