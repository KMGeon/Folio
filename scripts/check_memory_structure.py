#!/usr/bin/env python3
"""memory 안쪽 구조 검사 (docs/agents-md-refs/package-boundaries.md §2).

    ./scripts/check_memory_structure.sh               # 검사 + 이 검사의 시험 (Python 3.12 이상을 찾아 돌린다)
    python3 scripts/check_memory_structure.py         # 검사만
    python3 scripts/check_memory_structure.py --root . # 지정 경로 검사 (시험용)

막는 것:
1. 기능 폴더 사이의 import 순환 (container.py 같은 최상위 파일은 그 자체를 한 칸으로 센다)
2. 파일 사이의 import 순환
3. router 파일의 DB 직접 조회

import는 어디에 적혀 있든 센다: 함수 안쪽, TYPE_CHECKING 안쪽, importlib.import_module("...").
예외 목록은 없다. 순환이 생기면 함께 쓰는 코드를 더 밑의 폴더(shared·providers·db)로 내린다.
"""

from __future__ import annotations

import ast
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from check_boundaries import ROOT, _iter_py_files, _resolve_import_targets

PKG = "folio_memory_server"
PKG_DIR = f"memory/src/{PKG}"
DB_MODULES = ("sqlalchemy", "psycopg", f"{PKG}.db")
DB_CALLS = {"tx", "execute", "scalar", "scalars"}

Graph = dict[str, dict[str, str]]  # 부르는 쪽 → {불리는 쪽: 근거 "파일:줄"}


@dataclass
class Report:
    files: int
    routers: int
    folder_cycles: list[str]
    file_cycles: list[str]
    router_queries: list[str]

    @property
    def problems(self) -> list[str]:
        return [*self.folder_cycles, *self.file_cycles, *self.router_queries]


def _module(py: Path, pkg_root: Path) -> str:
    parts = py.relative_to(pkg_root).with_suffix("").parts
    return ".".join([PKG, *(parts[:-1] if parts[-1] == "__init__" else parts)])


def _folder(module: str) -> str:
    return module.split(".")[1] if "." in module else module


def _dynamic_imports(tree: ast.AST) -> list[tuple[int, str]]:
    """import_module("a.b")·__import__("a.b")처럼 이름을 글자로 적은 import."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name in ("import_module", "__import__"):
                out.append((node.lineno, node.args[0].value))
    return out


def _imports(py: Path, pkg_root: Path) -> list[tuple[int, str]]:
    return _resolve_import_targets(py, pkg_root, PKG) + _dynamic_imports(ast.parse(py.read_text("utf-8"), str(py)))


def _path(graph: Graph, start: str, goal: str) -> list[str]:
    """start에서 goal까지 가장 짧은 길 (한 걸음 이상). 없으면 빈 목록."""
    before: dict[str, str] = {}
    todo = deque([start])
    while todo:
        here = todo.popleft()
        for there in sorted(graph.get(here, {})):
            if there in before:
                continue
            before[there] = here
            if there == goal:
                path = [goal]
                while len(path) == 1 or path[-1] != start:
                    path.append(before[path[-1]])
                return path[::-1]
            todo.append(there)
    return []


def _cycles(graph: Graph, label: str) -> list[str]:
    """서로 닿는 칸끼리 한 묶음으로 센다. 묶음마다 가장 짧은 고리 하나를 근거와 함께 보여 준다."""
    reach: dict[str, set[str]] = {}
    for start in graph:
        seen: set[str] = set()
        todo = [start]
        while todo:
            for there in graph.get(todo.pop(), {}):
                if there not in seen:
                    seen.add(there)
                    todo.append(there)
        reach[start] = seen
    out, done = [], set()
    for start in sorted(graph):
        if start in done or start not in reach[start]:
            continue
        group = sorted(x for x in reach[start] if start in reach.get(x, set()))
        done.update(group)
        loop = min((_path(graph, x, x) for x in group), key=len)
        steps = "\n".join(f"    {graph[a][b]}: {a} → {b}" for a, b in zip(loop, loop[1:], strict=False))
        out.append(f"{label} 순환 ({len(group)}개가 한 묶음: {', '.join(group)}). 가장 짧은 고리:\n{steps}")
    return out


def _is_db_module(mod: str) -> bool:
    return any(mod == m or mod.startswith(f"{m}.") for m in DB_MODULES)


def _router_queries(py: Path, pkg_root: Path, rel: str) -> list[str]:
    found: dict[int, str] = {}
    for lineno, mod in _imports(py, pkg_root):
        if _is_db_module(mod):
            found.setdefault(lineno, f"'{mod}' import")
    for node in ast.walk(ast.parse(py.read_text("utf-8"), str(py))):
        if isinstance(node, ast.Attribute) and (node.attr == "db" or node.attr in DB_CALLS):
            found.setdefault(node.lineno, f"'.{node.attr}' 사용")
    return [f"{rel}:{n}: router의 DB 직접 조회 금지: {what} (그 기능의 service·기능 모듈로 옮긴다)" for n, what in sorted(found.items())]


def check(root: Path = ROOT) -> Report:
    pkg_root = root / PKG_DIR
    modules = {_module(py, pkg_root): py for py in _iter_py_files(pkg_root)}
    files: Graph = {m: {} for m in modules}
    folders: Graph = {_folder(m): {} for m in modules}
    queries: list[str] = []
    routers = 0
    for module, py in modules.items():
        rel = py.relative_to(root).as_posix()
        if py.stem == "router" or py.stem.endswith("_router"):
            routers += 1
            queries += _router_queries(py, pkg_root, rel)
        for lineno, target in _imports(py, pkg_root):
            if target not in modules or target == module:
                continue
            files[module].setdefault(target, f"{rel}:{lineno}")
            if _folder(target) != _folder(module):
                folders[_folder(module)].setdefault(_folder(target), f"{rel}:{lineno}")
    return Report(len(modules), routers, _cycles(folders, "기능 폴더"), _cycles(files, "파일"), queries)


def main(argv: list[str]) -> int:
    root = ROOT
    if len(argv) == 2 and argv[0] == "--root":
        root = Path(argv[1]).resolve()
    elif argv:
        print("사용법: python3 scripts/check_memory_structure.py [--root <경로>]", file=sys.stderr)
        return 2

    r = check(root)
    if not r.files or not r.routers:
        print(f"check_memory_structure: 검사할 파일이 없습니다 ({PKG_DIR}: 파일 {r.files}개, router {r.routers}개)")
        return 1
    for item in r.problems:
        print(item)
    print(
        f"check_memory_structure: 파일 {r.files}개, router {r.routers}개 · 폴더 순환 {len(r.folder_cycles)}, "
        f"파일 순환 {len(r.file_cycles)}, router의 DB 직접 조회 {len(r.router_queries)}줄"
    )
    return 1 if r.problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
