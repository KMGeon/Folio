#!/usr/bin/env python3
"""버전과 변경 기록을 한 번에 다룬다. 버전 줄기는 둘이다.

    folio    서버 묶음 (server·memory·web·db 이미지, 설치 묶음)   태그 v0.3.0          CHANGELOG.md
    plugin   에이전트 플러그인과 SDK                             태그 plugin-v0.6.2   integrations/CHANGELOG.md

    python3 scripts/release.py bump folio 0.3.0   # 버전 파일을 모두 고치고 '다음 버전' 칸에 버전과 날짜를 붙인다
    python3 scripts/release.py check              # 두 줄기의 버전 파일이 서로 같은지 (CI·커밋 전)
    python3 scripts/release.py tag v0.3.0         # 태그가 버전 파일·변경 기록과 맞는지 (릴리스 워크플로)
    python3 scripts/release.py notes v0.3.0       # 그 버전의 변경 기록만 출력 (릴리스 설명)
"""

from __future__ import annotations

import datetime
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUMBER = r"\d+\.\d+\.\d+"
UNRELEASED = "## [다음 버전]"


@dataclass(frozen=True)
class Line:
    prefix: str  # 태그 앞부분
    changelog: str
    files: tuple[tuple[str, str], ...]  # (파일, 버전 바로 앞까지의 정규식)


PYPROJECT = r'^version = "'
JSON = r'^\s*"version": "'


def locked(package: str) -> str:
    return rf'^name = "{package}"\nversion = "'


LINES = {
    "folio": Line("v", "CHANGELOG.md", (
        ("server/pyproject.toml", PYPROJECT),
        ("server/uv.lock", locked("folio-server")),
        ("memory/pyproject.toml", PYPROJECT),
        ("memory/uv.lock", locked("folio-memory-server")),
        ("memory/src/folio_memory_server/__init__.py", r'^__version__ = "'),
        ("web/package.json", JSON),
    )),
    "plugin": Line("plugin-v", "integrations/CHANGELOG.md", (
        ("memory/sdk/pyproject.toml", PYPROJECT),
        ("memory/sdk/src/folio_memory/_version.py", r'^__version__ = "'),
        ("memory/uv.lock", locked("folio-memory")),
        ("server/uv.lock", locked("folio-memory")),
        ("server/src/folio_server/inbox/release.py", r'^PLUGIN_VERSION = "'),
        ("integrations/claude-code/.claude-plugin/plugin.json", JSON),
        ("integrations/codex/.codex-plugin/plugin.json", JSON),
        ("integrations/antigravity/plugin.json", JSON),
        ("integrations/hermes/plugin.yaml", r'^version: "'),
        (".claude-plugin/marketplace.json", JSON),
    )),
}


class ReleaseError(Exception):
    pass


def find(root: Path, file: str, before: str) -> re.Match[str]:
    found = list(re.finditer(rf"(?P<before>{before})(?P<version>{NUMBER})", (root / file).read_text("utf-8"), re.M))
    if len(found) != 1:
        raise ReleaseError(f"{file}: 버전 줄이 {len(found)}개입니다 (1개여야 합니다)")
    return found[0]


def current(line: Line, root: Path = ROOT) -> str:
    """줄기의 버전. 파일마다 다르면 멈춘다."""
    versions = {file: find(root, file, before)["version"] for file, before in line.files}
    if len(set(versions.values())) != 1:
        raise ReleaseError("버전이 서로 다릅니다: " + ", ".join(f"{f} {v}" for f, v in versions.items()))
    return next(iter(versions.values()))


def notes(line: Line, version: str, root: Path = ROOT) -> str:
    text = (root / line.changelog).read_text("utf-8")
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    if not m or not m[1].strip():
        raise ReleaseError(f"{line.changelog}에 {version}의 변경 기록이 없습니다")
    return m[1].strip()


def parse_tag(tag: str) -> tuple[Line, str]:
    for line in LINES.values():
        if m := re.fullmatch(rf"{line.prefix}({NUMBER})", tag):
            return line, m[1]
    raise ReleaseError(f"태그 모양이 아닙니다: {tag} (v1.2.3 또는 plugin-v1.2.3)")


def check_tag(tag: str, root: Path = ROOT) -> str:
    line, version = parse_tag(tag)
    if (have := current(line, root)) != version:
        raise ReleaseError(f"태그는 {version}인데 버전 파일은 {have}입니다")
    notes(line, version, root)
    return version


def bump(line: Line, version: str, root: Path = ROOT, today: str | None = None) -> None:
    if not re.fullmatch(NUMBER, version):
        raise ReleaseError(f"버전 모양이 아닙니다: {version} (예: 0.3.0)")
    have = current(line, root)
    if tuple(map(int, version.split("."))) <= tuple(map(int, have.split("."))):
        raise ReleaseError(f"{version}은 지금 버전 {have}보다 높아야 합니다")
    log = root / line.changelog
    text = log.read_text("utf-8")
    m = re.search(rf"^{re.escape(UNRELEASED)}\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    if not m or not m[1].strip():
        raise ReleaseError(f"{line.changelog}의 '{UNRELEASED}' 칸이 비어 있습니다. 바뀐 것을 먼저 적으세요")
    for file, before in line.files:
        hit = find(root, file, before)
        path = root / file
        body = path.read_text("utf-8")
        path.write_text(body[: hit.start("version")] + version + body[hit.end("version") :], "utf-8")
    head = f"{UNRELEASED}\n\n## [{version}] - {today or datetime.date.today().isoformat()}\n"
    log.write_text(text[: m.start()] + head + text[m.start(1) :], "utf-8")


def main(argv: list[str]) -> int:
    try:
        match argv:
            case ["bump", name, version] if name in LINES:
                bump(LINES[name], version)
                if name == "plugin":  # 플러그인 안의 SDK 복사본도 새 버전이 되게
                    subprocess.run([sys.executable, str(ROOT / "integrations" / "sync.py")], check=True)
                # 두 줄기의 변경 기록이 모두 공개 화면 /docs 에 실린다
                subprocess.run([sys.executable, str(ROOT / "scripts" / "sync_site_docs.py")], check=True)
                print(f"{name} {version}. 커밋해서 main에 합친 뒤: git tag {LINES[name].prefix}{version}")
            case ["check"]:
                print(", ".join(f"{name} {current(line)}" for name, line in LINES.items()))
            case ["tag", tag]:
                print(check_tag(tag))
            case ["notes", tag]:
                print(notes(*parse_tag(tag)))
            case _:
                print(__doc__, file=sys.stderr)
                return 2
    except ReleaseError as e:
        print(f"release: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
