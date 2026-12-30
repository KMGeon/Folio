#!/usr/bin/env python3
"""바뀐 파일에 해당하는 검사만 골라 돌린다 (make check-changed).

    python3 scripts/check_changed.py                 # origin/main 대비 바뀐 파일 기준 실행
    python3 scripts/check_changed.py --dry-run       # 실행할 검사 목록만 출력
    python3 scripts/check_changed.py --base main     # 비교 기준 ref 지정
    python3 scripts/check_changed.py --files a b     # 지정 파일 기준으로 계획·실행

CI(.github/workflows/ci.yml)의 경로 필터와 같은 기준으로 패키지 검사를 고른다.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MEMORY_FILES = {
    "memory/pyproject.toml",
    "memory/uv.lock",
    "memory/Dockerfile",
    "memory/docker-compose.yml",
}
MEMORY_PREFIXES = (
    "memory/src/",
    "memory/sdk/",
    "memory/tests/",
    "memory/scripts/",
)
REPO_FILES = {
    "CHANGELOG.md",
    "Makefile",
    "ruff.toml",
    ".pre-commit-config.yaml",
    "server/pyproject.toml",
    "memory/pyproject.toml",
    "memory/sdk/pyproject.toml",
}
REPO_PREFIXES = (
    "docs/",
    "scripts/",
    "integrations/",
    "plugins/",
    "selfhost/",
    "memory/sdk/",
    "web/src/content/",
    "web/public/docs/",
)
BOUNDARY_PREFIXES = (
    "scripts/",
    "server/src/",
    "server/tests/",
    "memory/src/",
    "memory/tests/",
    "memory/sdk/src/",
    "integrations/hermes/",
    "web/src/",
)
API_TYPES_PREFIXES = (
    "server/src/",
    "memory/src/",
)
API_TYPES_FILES = {
    "scripts/gen_api_types.sh",
    "web/src/lib/api/schema.gen.ts",
    "web/src/lib/api/memory-schema.gen.ts",
}


def _git_lines(args: list[str], root: Path) -> list[str]:
    proc = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def resolve_base(root: Path, requested: str | None) -> str | None:
    candidates = [requested] if requested else ["origin/main", "main", "HEAD~1"]
    for ref in candidates:
        if not ref:
            continue
        proc = subprocess.run(["git", "rev-parse", "--verify", ref], cwd=root, capture_output=True, text=True)
        if proc.returncode == 0:
            return ref
    return None


def collect_changed_files(root: Path, base: str | None = None) -> list[str]:
    files: set[str] = set()
    ref = resolve_base(root, base)
    if ref:
        files.update(_git_lines(["diff", "--name-only", f"{ref}...HEAD"], root))
    files.update(_git_lines(["diff", "--name-only"], root))
    files.update(_git_lines(["diff", "--name-only", "--cached"], root))
    files.update(_git_lines(["ls-files", "--others", "--exclude-standard"], root))
    return sorted(files)


def _matches_memory(path: str) -> bool:
    return path == "ruff.toml" or path in MEMORY_FILES or path.startswith(MEMORY_PREFIXES)


def _matches_server(path: str) -> bool:
    return (
        path == "ruff.toml"
        or path.startswith(("server/", "memory/sdk/"))
        or (path.startswith("integrations/hermes/") and path.endswith(".py"))
    )


def _matches_web(path: str) -> bool:
    return path.startswith("web/")


def _matches_api_types(path: str) -> bool:
    return path in API_TYPES_FILES or path.startswith(API_TYPES_PREFIXES)


def _matches_repo(path: str) -> bool:
    return path in REPO_FILES or path.startswith(REPO_PREFIXES)


def _matches_boundaries(path: str) -> bool:
    return path.startswith(BOUNDARY_PREFIXES)


def plan_checks(changed: list[str]) -> list[tuple[str, list[str]]]:
    """바뀐 파일 목록 → 실행할 (이름, 명령) 목록."""
    if not changed:
        return []

    steps: list[tuple[str, list[str]]] = [
        ("public", ["scripts/python.sh", "scripts/check_public.py"]),
    ]

    if any(_matches_boundaries(p) for p in changed):
        steps.append(("boundaries", ["make", "check-boundaries"]))

    if any(_matches_repo(p) for p in changed):
        steps.extend(
            [
                ("plugins-sync", ["scripts/python.sh", "integrations/sync.py", "--check"]),
                ("site-docs", ["scripts/python.sh", "scripts/sync_site_docs.py", "--check"]),
                ("release-check", ["scripts/python.sh", "scripts/release.py", "check"]),
                ("scripts-tests", ["scripts/python.sh", "-m", "unittest", "discover", "-s", "scripts/tests"]),
                ("sync-versions-test", ["scripts/python.sh", "-m", "unittest", "integrations/tests/test_sync_versions.py"]),
                (
                    "shell-syntax",
                    ["bash", "-c", 'for f in selfhost/setup.sh selfhost/db/init.sh scripts/*.sh; do bash -n "$f" || exit 1; done'],
                ),
            ]
        )

    if any(_matches_memory(p) for p in changed):
        steps.append(("memory", ["make", "check-memory"]))

    if any(_matches_server(p) for p in changed):
        steps.append(("server", ["make", "check-server"]))

    if any(_matches_api_types(p) for p in changed):
        steps.append(("api-types", ["make", "check-api-types"]))

    if any(_matches_web(p) for p in changed):
        steps.append(("web", ["bash", "-c", "cd web && pnpm lint && pnpm typecheck && pnpm test"]))

    return steps


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="바뀐 파일에 해당하는 검사만 실행한다.")
    parser.add_argument("--base", help="비교 기준 git ref (기본: origin/main)")
    parser.add_argument("--files", nargs="*", help="직접 지정한 변경 파일 목록")
    parser.add_argument("--dry-run", action="store_true", help="실행하지 않고 계획만 출력")
    args = parser.parse_args(argv)

    changed = sorted(args.files) if args.files is not None else collect_changed_files(ROOT, args.base)
    if not changed:
        print("check_changed: 바뀐 파일이 없습니다.")
        return 0

    steps = plan_checks(changed)
    print(f"check_changed: 바뀐 파일 {len(changed)}개 → 검사 {len(steps)}단계 ({', '.join(name for name, _ in steps)})")
    if args.dry_run:
        for name, cmd in steps:
            print(f"  [{name}] {' '.join(cmd)}")
        return 0

    for name, cmd in steps:
        print(f"\n==> [{name}] {' '.join(cmd)}", flush=True)
        proc = subprocess.run(cmd, cwd=ROOT)
        if proc.returncode != 0:
            print(f"\ncheck_changed: [{name}] 실패 (종료 코드 {proc.returncode})", file=sys.stderr)
            return proc.returncode

    print(f"\ncheck_changed: {len(steps)}단계 모두 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
