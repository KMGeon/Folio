"""변경 범위 검사(scripts/check_changed.py) 경로 선택 단위 시험."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_changed as cc  # noqa: E402


def _names(files: list[str]) -> list[str]:
    return [name for name, _ in cc.plan_checks(files)]


class PlanChecksTest(unittest.TestCase):
    def test_empty_changes_runs_nothing(self):
        self.assertEqual(cc.plan_checks([]), [])

    def test_docs_only_skips_heavy_packages(self):
        names = _names(["docs/ARCHITECTURE.md", "docs/guide/quickstart.md"])
        self.assertIn("public", names)
        self.assertIn("site-docs", names)
        self.assertIn("scripts-tests", names)
        self.assertNotIn("memory", names)
        self.assertNotIn("server", names)
        self.assertNotIn("web", names)
        self.assertNotIn("api-types", names)

    def test_server_change_runs_server_boundaries_and_api_types_only(self):
        names = _names(["server/src/folio_server/inbox/router.py"])
        self.assertEqual(names, ["public", "boundaries", "server", "api-types"])

    def test_memory_sdk_change_triggers_memory_server_and_repo_sync(self):
        names = _names(["memory/sdk/src/folio_memory/client.py"])
        self.assertIn("boundaries", names)
        self.assertIn("plugins-sync", names)
        self.assertIn("memory", names)
        self.assertIn("server", names)
        self.assertNotIn("web", names)

    def test_web_change_runs_web_and_boundaries(self):
        names = _names(["web/src/components/app/section.tsx"])
        self.assertEqual(names, ["public", "boundaries", "web"])

    def test_ruff_toml_triggers_both_python_packages(self):
        names = _names(["ruff.toml"])
        self.assertIn("memory", names)
        self.assertIn("server", names)
        self.assertNotIn("web", names)


if __name__ == "__main__":
    unittest.main()
