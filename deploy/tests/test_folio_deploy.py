"""컨트롤러의 순수 로직 시험 (서버·도커 없이)."""

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def load(root: str):
    os.environ["FOLIO_ROOT"] = root
    loader = importlib.machinery.SourceFileLoader("folio_deploy", str(HERE / "folio-deploy"))
    spec = importlib.util.spec_from_loader("folio_deploy", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class DeployTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fd = load(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_image_names_are_strict(self):
        ok = self.fd.IMAGE_RE.match
        self.assertTrue(ok("folio-server:" + "a" * 40))
        self.assertTrue(ok("folio-db:0123abc"))
        for bad in ("folio-server", "evil:latest", "folio-server:x;rm", "folio-web:../x", "folio-server:" + "a" * 70):
            self.assertFalse(ok(bad), bad)

    def test_read_map_ignores_comments(self):
        (Path(self.tmp.name) / "router").mkdir()
        self.fd.MAPFILE.write_text("# note\nserver blue\nweb green\n")
        self.assertEqual(self.fd.read_map(), {"server": "blue", "web": "green"})

    def test_install_env_only_reports_changes_and_is_private(self):
        work = Path(self.tmp.name) / "w"
        (work / "env").mkdir(parents=True)
        (work / "env" / "server.env").write_text("A=1\n")
        self.assertEqual(self.fd.install_env(work), {"server"})
        dst = self.fd.ENV_DIR / "server.env"
        self.assertEqual(oct(dst.stat().st_mode & 0o777), "0o600")
        (work / "env" / "server.env").write_text("A=1\n")
        self.assertEqual(self.fd.install_env(work), set())

    def test_install_config_allows_only_known_files(self):
        work = Path(self.tmp.name) / "w"
        (work / "config").mkdir(parents=True)
        (work / "config" / "jobs.toml").write_text("x = 1\n")
        self.assertEqual(self.fd.install_config(work), {"server"})
        self.assertEqual(oct((self.fd.CONFIG_DIR / "jobs.toml").stat().st_mode & 0o777), "0o644")
        self.assertEqual(self.fd.install_config(work), set())
        (work / "config" / "evil.sh").write_text("rm -rf /\n")
        with self.assertRaises(RuntimeError):
            self.fd.install_config(work)

    def test_env_file_vars(self):
        self.fd.ENV_DIR.mkdir(parents=True)
        (self.fd.ENV_DIR / "db.env").write_text("# c\nX=a=b\nY=2\n")
        self.assertEqual(self.fd.env_file_vars("db"), {"X": "a=b", "Y": "2"})


if __name__ == "__main__":
    unittest.main()
