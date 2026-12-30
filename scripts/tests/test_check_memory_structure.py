"""memory 안쪽 구조 검사(scripts/check_memory_structure.py) 단위 시험."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_memory_structure as cms  # noqa: E402

P = "folio_memory_server"
GOOD = {
    "pages/router.py": f"from {P}.pages import service\n\ndef get(app):\n    return service.get(app)\n",
    "pages/service.py": f"from sqlalchemy import select\nfrom {P}.db.models import Page\n\ndef get(app):\n    with app.db.tx() as s:\n"
    "        return s.scalar(select(Page))\n",
    "db/models.py": "class Page: ...\n",
}


class MemoryStructureTest(unittest.TestCase):
    def _root(self, files: dict[str, str]) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for rel, content in files.items():
            p = Path(tmp.name) / cms.PKG_DIR / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        return Path(tmp.name)

    def _check(self, files: dict[str, str]) -> cms.Report:
        return cms.check(self._root(files))

    def _main(self, root: Path) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cms.main(["--root", str(root)])
        return code, out.getvalue()

    def test_repo_passes(self):
        self.assertEqual(cms.check().problems, [])

    def test_good_layers_pass(self):
        code, out = self._main(self._root(GOOD))
        self.assertEqual(code, 0, out)

    def test_nothing_to_check_fails(self):
        self.assertEqual(self._main(self._root({}))[0], 1)
        self.assertEqual(self._main(self._root({"db/models.py": ""}))[0], 1)  # router가 없다

    def test_folder_cycle_without_file_cycle(self):
        files = {
            "ingest/lines.py": f"from {P}.extract import service\n",
            "ingest/episodes.py": "",
            "extract/service.py": f"from {P}.ingest.episodes import x\n",
        }
        r = self._check(GOOD | files)
        self.assertEqual((len(r.folder_cycles), len(r.file_cycles)), (1, 0))
        self.assertIn("extract, ingest", r.folder_cycles[0])
        self.assertIn("ingest/lines.py:1", r.folder_cycles[0])
        self.assertEqual(self._main(self._root(GOOD | files))[0], 1)

    def test_long_folder_cycle_is_one_group(self):
        files = {f"{a}/x.py": f"import {P}.{b}.x\n" for a, b in (("a", "b"), ("b", "c"), ("c", "a"))}
        r = self._check(GOOD | files)
        self.assertEqual((len(r.folder_cycles), len(r.file_cycles)), (1, 1))
        self.assertIn("a, b, c", r.folder_cycles[0])

    def test_file_cycle_inside_one_folder(self):
        r = self._check(GOOD | {"pages/dream.py": "from . import cards\n", "pages/cards.py": "from .dream import run\n"})
        self.assertEqual((len(r.folder_cycles), len(r.file_cycles)), (0, 1))

    def test_top_level_file_counts_as_its_own_box(self):
        r = self._check(GOOD | {"container.py": "from .ai import runtime\n", "ai/runtime.py": f"from {P} import container\n"})
        self.assertEqual((len(r.folder_cycles), len(r.file_cycles)), (1, 1))

    def test_hidden_imports_count(self):
        hidden = {
            "함수 안쪽": f"def f():\n    from {P}.ai import config\n",
            "TYPE_CHECKING": f"from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from {P}.ai.config import X\n",
            "import_module": f"import importlib\ndef f():\n    return importlib.import_module('{P}.ai.config')\n",
        }
        for how, code in hidden.items():
            with self.subTest(how):
                r = self._check(GOOD | {"ai/config.py": f"from {P}.providers import registry\n", "providers/registry.py": code})
                self.assertEqual((len(r.folder_cycles), len(r.file_cycles)), (1, 1))

    def test_router_direct_query_blocked(self):
        bad = {
            "sqlalchemy": "from sqlalchemy import select\n",
            "모델": f"from {P}.db.models import Page\n",
            "함수 안쪽 모델": f"def f():\n    from {P}.db import models\n",
            "세션 열기": "def f(A):\n    with A().db.tx() as s:\n        pass\n",
            "연결 넘기기": "def f(A, g):\n    return g(A().db)\n",
            "받은 세션으로 조회": "def f(s, q):\n    return s.execute(q)\n",
        }
        for how, code in bad.items():
            for name in ("pages/router.py", "pages/admin_router.py"):
                with self.subTest(how, file=name):
                    r = self._check(GOOD | {name: code})
                    self.assertEqual(len(r.router_queries), 1, r.router_queries)
                    self.assertIn(name, r.router_queries[0])
        self.assertEqual(self._main(self._root(GOOD | {"pages/router.py": bad["세션 열기"]}))[0], 1)


if __name__ == "__main__":
    unittest.main()
