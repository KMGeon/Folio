"""integrations/sync.py --check: server 가 아는 플러그인 판(PLUGIN_VERSION)이 plugin.json 과 같아야 한다."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sync  # noqa: E402


class SyncVersions(unittest.TestCase):
    def test_check_flags_server_version_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "release.py"
            fake.write_text('PLUGIN_VERSION = "0.0.1"\n')
            problems = sync.server_problems(fake)
            self.assertEqual(len(problems), 1)
            self.assertIn("server PLUGIN_VERSION 0.0.1", problems[0])
            fake.write_text("# 판이 없다\n")
            self.assertIn("server PLUGIN_VERSION None", sync.server_problems(fake)[0])

    def test_check_clean_on_repo(self):
        self.assertEqual(sync.server_plugin_version(), sync.json.loads(sync.PLUGIN_MANIFEST.read_text())["version"])
        self.assertEqual(sync.check(), [])


if __name__ == "__main__":
    unittest.main()
