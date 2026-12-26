from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "check_commit_msg.py"


def run(*args: str) -> int:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True).returncode


class CheckCommitMsg(unittest.TestCase):
    def test_titles(self) -> None:
        for title in ("feat(memory): 회사를 고른다", "fix(memory,server): 고친다", "feat(web)!: 바꾼다", "docs: 적는다", "build(deps): bump x"):
            self.assertEqual(run("--title", title), 0, title)
        for title in ("회사를 고른다", "feat 회사를 고른다", "feat:회사", "feat: ", "Feat: 회사", "wip: 회사", "Merge pull request #1", ""):
            self.assertEqual(run("--title", title), 1, title)

    def test_commit_message_file(self) -> None:
        cases = {
            "\n# 안내\nfix(web): 고친다\n\n본문": 0,
            "Merge branch 'main' into x": 0,
            "fixup! feat: 더한다": 0,
            "# 안내만 있다\n": 0,
            "고친다\n\nfix: 본문에 있는 것은 제목이 아니다": 1,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "MSG"
            for text, expected in cases.items():
                path.write_text(text, "utf-8")
                self.assertEqual(run(str(path)), expected, text)


if __name__ == "__main__":
    unittest.main()
