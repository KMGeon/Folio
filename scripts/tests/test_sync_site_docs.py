"""문서 옮기기: 링크·그림·GitHub 전용 문법이 화면에서 통하는 모양으로 바뀌는지."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sync_site_docs as sync  # noqa: E402


def convert(text: str, source: str = "docs/guide/usage.md") -> str:
    return sync.convert(source, "# 제목\n\n" + text, set())[1].strip()


class ConvertTest(unittest.TestCase):
    def test_links(self):
        self.assertEqual(convert("[가](mcp.md#우편함-도구)"), "[가](/docs/mcp#우편함-도구)")
        self.assertEqual(convert("[가](../README.md)"), "[가](/docs)")
        self.assertEqual(convert("[가](../../selfhost/README.md)"), "[가](/docs/selfhost)")
        self.assertEqual(convert("[가](../../integrations/plugins.md)"), f"[가]({sync.GITHUB}integrations/plugins.md)")
        for same in ("[가](https://example.com/a.md)", "[가](#여기)"):
            self.assertEqual(convert(same), same)

    def test_missing_target_stops(self):
        with self.assertRaises(SystemExit):
            convert("[가](no-such-file.md)")

    def test_code_blocks_are_left_alone(self):
        code = "```md\n[가](mcp.md)\n```"
        self.assertEqual(convert(code), code)

    def test_images(self):
        images: set[str] = set()
        html = '# 제목\n\n<p align="center">\n  <img src="../assets/memory-layers.png" alt="비교" width="100%">\n</p>\n'
        _, body = sync.convert("docs/guide/memory-layers.md", html, images)
        self.assertEqual(body.strip(), "![비교](/docs/assets/memory-layers.png)")
        self.assertEqual(images, {"docs/assets/memory-layers.png"})

    def test_benchmark_picture_becomes_numbers(self):
        images: set[str] = set()
        _, body = sync.convert("docs/guide/benchmark.md", "# 제목\n\n![비교](../assets/benchmark-locomo.png)\n", images)
        got = json.loads(body.strip().removeprefix("```benchmark\n").removesuffix("```"))
        self.assertEqual(got["title"], "비교")
        self.assertEqual([r["system"] for r in got["rows"]][:2], ["Hindsight", "Folio 페이지 + 원문 근거"])
        self.assertEqual(got["rows"][1], {"system": "Folio 페이지 + 원문 근거", "accuracy": 82.73, "tokens": 8726, "seconds": 0.571})
        self.assertEqual(images, set())

    def test_github_alert(self):
        self.assertEqual(convert("> [!IMPORTANT]\n> 글"), "> **중요**: 글")

    def test_changelog_headings(self):
        got = convert("## [다음 버전]\n\n### 추가\n\n- 아직\n\n## [0.3.0] - 2026-12-24\n\n글", "CHANGELOG.md")
        self.assertEqual(got, "## 0.3.0 - 2026-12-24\n\n글")


class CommittedTest(unittest.TestCase):
    def test_committed_copy_is_current(self):
        self.assertEqual(sync.main(["--check"]), 0)


if __name__ == "__main__":
    unittest.main()
