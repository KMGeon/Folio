#!/usr/bin/env python3
"""패키지·층 경계 정적 검사 (docs/agents-md-refs/package-boundaries.md).

    python3 scripts/check_boundaries.py          # 저장소 전체 검사
    python3 scripts/check_boundaries.py --root . # 지정 경로 검사 (시험용)

막는 것:
1. server ↔ memory 상호 import 금지 (공유 코드는 memory/sdk = folio_memory 만 허용)
2. memory/sdk · integrations/hermes 표준 라이브러리 외 import 금지
3. server · memory 내부 층 규칙 (하위 층 → router import 금지, 기능 간 router import 금지)
4. web/src 에서 @supabase/* import 금지
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STDLIB = set(sys.stdlib_module_names) | {"__future__"}

# 기능 간 router import 의 명시적 예외 (줄어들기만 한다: 코드에서 빠지면 이 목록에서도 지워야 통과).
ALLOWED_CROSS_ROUTER_IMPORTS: dict[str, set[tuple[str, str]]] = {
    "memory": {
        ("mcp/router.py", "folio_memory_server.ingest.router"),
        ("mcp/router.py", "folio_memory_server.pages.router"),
        ("mcp/router.py", "folio_memory_server.search.router"),
    },
    "server": {
        ("accounts/router.py", "folio_server.auth.password_router"),
    },
}

# 앱 조립·진입점은 기능 router 를 가져올 수 있다.
ENTRYPOINT_FILES = {"main.py", "cli.py", "api/app.py"}

JS_IMPORT_RE = re.compile(
    r"""(?:^|[\s;])(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\)""",
    re.M,
)


def _iter_py_files(base: Path) -> list[Path]:
    if not base.exists():
        return []
    return sorted(p for p in base.rglob("*.py") if "__pycache__" not in p.parts)


def _resolve_import_targets(py_file: Path, pkg_root: Path, pkg_name: str) -> list[tuple[int, str]]:
    """파일의 모든 import 를 (줄 번호, 절대 모듈 경로) 로 풀어 돌려준다."""
    rel = py_file.relative_to(pkg_root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        module_parts = [pkg_name, *parts[:-1]]
        is_pkg = True
    else:
        module_parts = [pkg_name, *parts]
        is_pkg = False

    tree = ast.parse(py_file.read_text("utf-8"), str(py_file))
    results: list[tuple[int, str]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                results.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base_mod = node.module or ""
                if base_mod:
                    results.append((node.lineno, base_mod))
                    for alias in node.names:
                        if alias.name != "*":
                            results.append((node.lineno, f"{base_mod}.{alias.name}"))
            else:
                # 상대 import 를 절대 모듈 이름으로 바꾼다.
                anchor = module_parts if is_pkg else module_parts[:-1]
                up = node.level - 1
                prefix = anchor[: len(anchor) - up] if up <= len(anchor) else []
                mod_parts = prefix + ([*node.module.split(".")] if node.module else [])
                if mod_parts:
                    base_mod = ".".join(mod_parts)
                    results.append((node.lineno, base_mod))
                    for alias in node.names:
                        if alias.name != "*":
                            results.append((node.lineno, f"{base_mod}.{alias.name}"))
    return results


def _is_router_module(mod: str, pkg_name: str) -> bool:
    if not mod.startswith(f"{pkg_name}."):
        return False
    parts = mod.split(".")
    # 예: folio_server.auth.router, folio_server.auth.password_router, folio_server.auth.router.func
    return any(seg == "router" or seg.endswith("_router") for seg in parts[1:])


def _router_module_key(mod: str, pkg_name: str) -> str:
    parts = mod.split(".")
    for idx in range(1, len(parts)):
        if parts[idx] == "router" or parts[idx].endswith("_router"):
            return ".".join(parts[: idx + 1])
    return mod


def _check_cross_package(root: Path, problems: list[str]) -> None:
    rules = [
        ("server/src", "folio_server", "folio_memory_server"),
        ("server/tests", "server_tests", "folio_memory_server"),
        ("memory/src", "folio_memory_server", "folio_server"),
        ("memory/tests", "memory_tests", "folio_server"),
    ]
    for rel_dir, pkg_name, forbidden in rules:
        base = root / rel_dir
        for py in _iter_py_files(base):
            seen: set[int] = set()
            for lineno, mod in _resolve_import_targets(py, base, pkg_name):
                top = mod.split(".", 1)[0]
                if top == forbidden and lineno not in seen:
                    seen.add(lineno)
                    rel = py.relative_to(root).as_posix()
                    problems.append(
                        f"{rel}:{lineno}: 금지된 패키지 간 import '{mod}' ({forbidden} 직접 참조 금지, memory/sdk 사용)"
                    )


def _check_stdlib_only(root: Path, rel_dir: str, own_pkg: str | None, problems: list[str]) -> None:
    base = root / rel_dir
    for py in _iter_py_files(base):
        pkg_name = own_pkg or py.stem
        seen: set[tuple[int, str]] = set()
        for lineno, mod in _resolve_import_targets(py, base, pkg_name):
            top = mod.split(".", 1)[0]
            if top in STDLIB or (own_pkg and top == own_pkg):
                continue
            key = (lineno, top)
            if key in seen:
                continue
            seen.add(key)
            rel = py.relative_to(root).as_posix()
            problems.append(f"{rel}:{lineno}: 표준 라이브러리 외 import '{top}' 금지 ({rel_dir}는 의존성 0 유지)")


def _check_layers(root: Path, area: str, rel_pkg: str, pkg_name: str, problems: list[str]) -> None:
    pkg_root = root / rel_pkg
    if not pkg_root.exists():
        return
    allowed = ALLOWED_CROSS_ROUTER_IMPORTS.get(area, set())
    used_allowed: set[tuple[str, str]] = set()

    for py in _iter_py_files(pkg_root):
        rel_in_pkg = py.relative_to(pkg_root).as_posix()
        if rel_in_pkg in ENTRYPOINT_FILES:
            continue

        rel_from_root = py.relative_to(root).as_posix()
        is_router_file = py.stem == "router" or py.stem.endswith("_router")
        feature = py.relative_to(pkg_root).parts[0] if len(py.relative_to(pkg_root).parts) > 1 else ""

        seen_router_mods: set[str] = set()
        for lineno, mod in _resolve_import_targets(py, pkg_root, pkg_name):
            if not _is_router_module(mod, pkg_name):
                continue
            rmod = _router_module_key(mod, pkg_name)
            if rmod in seen_router_mods:
                continue
            seen_router_mods.add(rmod)

            target_parts = rmod.split(".")
            target_feature = target_parts[1] if len(target_parts) > 1 else ""

            if not is_router_file:
                problems.append(
                    f"{rel_from_root}:{lineno}: 하위 층에서 router '{rmod}' import 금지 (router → service → repo → db)"
                )
            elif target_feature != feature:
                key = (rel_in_pkg, rmod)
                if key in allowed:
                    used_allowed.add(key)
                else:
                    problems.append(
                        f"{rel_from_root}:{lineno}: 다른 기능의 router '{rmod}' import 금지 (해당 기능의 service/deps 사용)"
                    )

    # 톱니바퀴(ratchet) 규칙: 허용 예외가 코드에서 사라졌으면 목록에서도 지워야 한다.
    for stale_file, stale_target in sorted(allowed - used_allowed):
        if (pkg_root / stale_file).exists():
            problems.append(
                f"scripts/check_boundaries.py: 더 이상 쓰이지 않는 예외 ({area}: {stale_file} → {stale_target})를 "
                "ALLOWED_CROSS_ROUTER_IMPORTS 에서 지워 주세요."
            )


def _check_web_boundaries(root: Path, problems: list[str]) -> None:
    web_src = root / "web" / "src"
    if not web_src.exists():
        return
    for ext in ("*.ts", "*.tsx", "*.js", "*.jsx", "*.mjs"):
        for path in sorted(web_src.rglob(ext)):
            text = path.read_text("utf-8")
            for m in JS_IMPORT_RE.finditer(text):
                spec = m.group(1) or m.group(2) or ""
                if spec.startswith("@supabase/"):
                    lineno = text.count("\n", 0, m.start()) + 1
                    rel = path.relative_to(root).as_posix()
                    problems.append(f"{rel}:{lineno}: 제거된 '@supabase/*' import 금지 ({spec})")


def check(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    _check_cross_package(root, problems)
    _check_stdlib_only(root, "memory/sdk/src/folio_memory", "folio_memory", problems)
    _check_stdlib_only(root, "integrations/hermes", "hermes", problems)  # Hermes가 폴더째 패키지로 읽어 상대 import를 쓴다
    _check_layers(root, "server", "server/src/folio_server", "folio_server", problems)
    _check_layers(root, "memory", "memory/src/folio_memory_server", "folio_memory_server", problems)
    _check_web_boundaries(root, problems)
    return problems


def main(argv: list[str]) -> int:
    root = ROOT
    if len(argv) == 2 and argv[0] == "--root":
        root = Path(argv[1]).resolve()
    elif argv:
        print("사용법: python3 scripts/check_boundaries.py [--root <경로>]", file=sys.stderr)
        return 2

    problems = check(root)
    for item in problems:
        print(item)
    if problems:
        print(f"check_boundaries: 경계 위반 {len(problems)}건 (docs/agents-md-refs/package-boundaries.md 참고)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
