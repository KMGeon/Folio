"""패키지·층 경계 검사(scripts/check_boundaries.py) 단위 시험."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_boundaries as cb  # noqa: E402


def _write(root: Path, rel: str, content: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


class BoundaryRulesTest(unittest.TestCase):
    def test_repo_passes(self):
        self.assertEqual(cb.check(), [])

    def test_forbids_server_importing_memory_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "server/src/folio_server/foo/service.py", "from folio_memory_server.pages import dream\n")
            problems = cb.check(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("folio_memory_server", problems[0])

    def test_forbids_memory_importing_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "memory/src/folio_memory_server/foo/service.py", "import folio_server.auth.tokens\n")
            problems = cb.check(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("folio_server", problems[0])

    def test_sdk_allows_stdlib_and_self_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "memory/sdk/src/folio_memory/ok.py", "import json\nfrom . import client\n")
            _write(root, "memory/sdk/src/folio_memory/bad.py", "import httpx\n")
            problems = cb.check(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("httpx", problems[0])

    def test_hermes_allows_stdlib_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "integrations/hermes/folio_inbox_mcp.py", "import json\nimport requests\n")
            _write(root, "integrations/hermes/plugin.py", "from .lib.folio_memory import hooks\n")
            problems = cb.check(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("requests", problems[0])

    def test_lower_layer_cannot_import_router(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "server/src/folio_server/inbox/service.py", "from folio_server.inbox import router\n")
            problems = cb.check(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("하위 층에서 router", problems[0])

    def test_cross_feature_router_import_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "server/src/folio_server/inbox/router.py", "from folio_server.jobs.router import router\n")
            problems = cb.check(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("다른 기능의 router", problems[0])

    def test_stale_allowlist_entry_fails_like_ratchet(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "server/src/folio_server/accounts/router.py", "from folio_server.auth import passwords\n")
            problems = cb.check(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("ALLOWED_CROSS_ROUTER_IMPORTS", problems[0])

    def test_web_cannot_import_supabase(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "web/src/lib/client.ts", "import { createClient } from '@supabase/supabase-js';\n")
            problems = cb.check(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("@supabase/", problems[0])


if __name__ == "__main__":
    unittest.main()
