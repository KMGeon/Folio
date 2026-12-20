#!/usr/bin/env python3
"""플러그인 묶기: SDK(sdk/python/src/folio_memory)를 각 플러그인 lib/에 복사한다.

원본은 SDK 한 곳뿐이다. 플러그인 안의 lib/는 손으로 고치지 않는다.
    python plugins/sync.py          # 복사
    python plugins/sync.py --check  # 복사본이 원본과 같은지만 확인 (테스트·CI)
"""

from __future__ import annotations

import filecmp
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "memory" / "sdk" / "src" / "folio_memory"
PLUGINS = ["claude-code", "antigravity"]
LAUNCHER = '''#!/usr/bin/env python3
"""플러그인에 묶인 folio-memory CLI (lib/folio_memory 사용, 설치 필요 없음)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from folio_memory.cli import main  # noqa: E402

sys.exit(main())
'''


def _files(d: Path) -> list[Path]:
    return sorted(p.relative_to(d) for p in d.rglob("*.py") if "__pycache__" not in p.parts)


def check() -> list[str]:
    problems = []
    for name in PLUGINS:
        lib = ROOT / "plugins" / name / "lib" / "folio_memory"
        if _files(lib) != _files(SDK):
            problems.append(f"{name}: file list differs")
            continue
        for rel in _files(SDK):
            if not filecmp.cmp(SDK / rel, lib / rel, shallow=False):
                problems.append(f"{name}: {rel} differs")
    return problems


def sync() -> None:
    for name in PLUGINS:
        base = ROOT / "plugins" / name
        lib = base / "lib" / "folio_memory"
        if lib.exists():
            shutil.rmtree(lib)
        shutil.copytree(SDK, lib, ignore=shutil.ignore_patterns("__pycache__"))
        launcher = base / "bin" / "folio-memory"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text(LAUNCHER)
        launcher.chmod(0o755)
        print(f"synced {name}")


if __name__ == "__main__":
    if "--check" in sys.argv:
        bad = check()
        print("\n".join(bad) or "plugins in sync")
        sys.exit(1 if bad else 0)
    sync()
