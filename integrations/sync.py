#!/usr/bin/env python3
"""플러그인 묶기: SDK(memory/sdk/src/folio_memory)를 각 플러그인 lib/에 복사한다.

원본은 SDK 한 곳뿐이다. 플러그인 안의 lib/는 손으로 고치지 않는다.
    python integrations/sync.py          # 복사
    python integrations/sync.py --check  # 복사본이 원본과 같은지, 판 번호(마켓·server PLUGIN_VERSION)가 맞는지만 확인 (테스트·CI)
"""

from __future__ import annotations

import filecmp
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "memory" / "sdk" / "src" / "folio_memory"
PLUGINS = ["claude-code", "codex", "antigravity", "hermes", "kimi"]
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
# server 가 아는 최신 플러그인 판 (우편함 버전 동기화의 [모두 업데이트]가 이 판을 원하는 판으로 정한다).
SERVER_RELEASE = ROOT / "server" / "src" / "folio_server" / "inbox" / "release.py"
PLUGIN_MANIFEST = ROOT / "integrations" / "claude-code" / ".claude-plugin" / "plugin.json"
KIMI_MANIFEST = ROOT / "integrations" / "kimi" / "kimi.plugin.json"  # 판은 여기서 PLUGIN_MANIFEST에 맞춘다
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


def _marketplace_versions() -> tuple[dict, list[tuple[dict, str]]]:
    """마켓플레이스 항목과, 그 항목이 가리키는 plugin.json 의 버전(버전의 원본)을 짝지어 돌려준다."""
    market = json.loads(MARKETPLACE.read_text())
    pairs = []
    for entry in market.get("plugins", []):
        manifest = (ROOT / entry["source"]).resolve() / ".claude-plugin" / "plugin.json"
        pairs.append((entry, json.loads(manifest.read_text())["version"]))
    return market, pairs


def server_plugin_version(path: Path = SERVER_RELEASE) -> str | None:
    """server inbox/release.py 의 PLUGIN_VERSION (없으면 None)."""
    m = re.search(r'^PLUGIN_VERSION\s*=\s*"([^"]+)"', path.read_text(), re.M) if path.exists() else None
    return m.group(1) if m else None


def server_problems(path: Path = SERVER_RELEASE, manifest: Path = PLUGIN_MANIFEST) -> list[str]:
    plugin = json.loads(manifest.read_text())["version"]
    server = server_plugin_version(path)
    return [] if server == plugin else [f"server PLUGIN_VERSION {server} != plugin.json {plugin} ({path.relative_to(ROOT) if path.is_relative_to(ROOT) else path})"]


def check() -> list[str]:
    problems = server_problems() + [
        f"marketplace {entry['name']}: {entry.get('version')} != plugin.json {version}"
        for entry, version in _marketplace_versions()[1]
        if entry.get("version") != version
    ]
    plugin, kimi = (json.loads(p.read_text())["version"] for p in (PLUGIN_MANIFEST, KIMI_MANIFEST))
    if kimi != plugin:
        problems.append(f"kimi.plugin.json {kimi} != plugin.json {plugin}")
    for name in PLUGINS:
        lib = ROOT / "integrations" / name / "lib" / "folio_memory"
        if _files(lib) != _files(SDK):
            problems.append(f"{name}: file list differs")
            continue
        for rel in _files(SDK):
            if not filecmp.cmp(SDK / rel, lib / rel, shallow=False):
                problems.append(f"{name}: {rel} differs")
    return problems


def sync() -> None:
    for name in PLUGINS:
        base = ROOT / "integrations" / name
        lib = base / "lib" / "folio_memory"
        if lib.exists():
            shutil.rmtree(lib)
        shutil.copytree(SDK, lib, ignore=shutil.ignore_patterns("__pycache__"))
        launcher = base / "bin" / "folio-memory"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text(LAUNCHER)
        launcher.chmod(0o755)
        print(f"synced {name}")
    market, pairs = _marketplace_versions()
    for entry, version in pairs:
        entry["version"] = version
    MARKETPLACE.write_text(json.dumps(market, ensure_ascii=False, indent=2) + "\n")
    kimi = {**json.loads(KIMI_MANIFEST.read_text()), "version": json.loads(PLUGIN_MANIFEST.read_text())["version"]}
    KIMI_MANIFEST.write_text(json.dumps(kimi, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    if "--check" in sys.argv:
        bad = check()
        print("\n".join(bad) or "plugins in sync")
        sys.exit(1 if bad else 0)
    sync()
