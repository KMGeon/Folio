"""설치 안내문과 그것을 돌리는 시험이 어긋나지 않았는지. 진짜 설치는 CI 의 guide job 이 한다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install_guide as g


class Guide(unittest.TestCase):
    text = g.GUIDE.read_text(encoding="utf-8")

    def test_every_box_has_an_expected_answer(self):
        counts = {step: len(found) for step, found in g.boxes(self.text).items() if found}
        self.assertEqual(counts, {step: len(wanted) for step, wanted in g.EXPECT.items()})

    def test_downloads_the_bundle_the_test_swaps(self):
        self.assertIn(g.BUNDLE, self.text)

    def test_windows_clipboard_commands_are_the_ones_in_the_table(self):
        for command in g.CLIPBOARD["wsl"]:
            self.assertIn(f"`{command}`", self.text)


if __name__ == "__main__":
    unittest.main()
