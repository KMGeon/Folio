"""scripts/release.py: 버전 올리기·태그 확인·변경 기록 뽑기."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release  # noqa: E402

FOLIO, PLUGIN = release.LINES["folio"], release.LINES["plugin"]


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for line in (FOLIO, PLUGIN):
            for file, _ in line.files:
                (self.root / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(release.ROOT / file, self.root / file)
            (self.root / line.changelog).parent.mkdir(parents=True, exist_ok=True)
            (self.root / line.changelog).write_text("# 변경 기록\n\n## [다음 버전]\n\n- 새 기능\n\n## [0.0.1] - 2026-01-01\n\n- 처음\n")

    def test_repo_versions_agree(self):
        for line in (FOLIO, PLUGIN):
            release.notes(line, release.current(line))

    def test_bump_moves_every_file_and_the_changelog(self):
        plugin_before = release.current(PLUGIN, self.root)
        release.bump(FOLIO, "9.0.0", self.root, "2026-12-24")
        self.assertEqual(release.check_tag("v9.0.0", self.root), "9.0.0")
        self.assertEqual(release.current(PLUGIN, self.root), plugin_before)  # 다른 줄기는 그대로
        self.assertEqual(release.notes(FOLIO, "9.0.0", self.root), "- 새 기능")
        self.assertEqual(release.notes(FOLIO, "0.0.1", self.root), "- 처음")
        self.assertIn("## [9.0.0] - 2026-12-24", (self.root / FOLIO.changelog).read_text())
        with self.assertRaisesRegex(release.ReleaseError, "비어 있습니다"):
            release.bump(FOLIO, "9.0.1", self.root)

    def test_bump_refuses_the_same_or_an_older_version(self):
        for version in (release.current(FOLIO, self.root), "0.0.1", "1.0", "v9.0.0"):
            with self.assertRaises(release.ReleaseError):
                release.bump(FOLIO, version, self.root)

    def test_tag_must_match_the_files(self):
        for tag in ("v99.0.0", "0.3.0", "plugin-v99.0.0", "v1.0.0-rc1"):
            with self.assertRaises(release.ReleaseError):
                release.check_tag(tag, self.root)

    def test_one_forgotten_file_is_caught(self):
        path = self.root / "web/package.json"
        path.write_text(path.read_text().replace(release.current(FOLIO, self.root), "0.0.9", 1))
        with self.assertRaisesRegex(release.ReleaseError, "서로 다릅니다"):
            release.current(FOLIO, self.root)


if __name__ == "__main__":
    unittest.main()
