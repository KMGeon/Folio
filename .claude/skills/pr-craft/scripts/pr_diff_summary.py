#!/usr/bin/env python3
"""Print a one-row Markdown diff summary table for a pull request.

Usage: pr_diff_summary.py [BASE]
BASE defaults to the remote default branch (origin/HEAD), then origin/main, origin/master, main, master.
Counts `git diff --numstat BASE...HEAD`. Binary files count toward Files only.
"""

from __future__ import annotations

import subprocess
import sys


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True)


def default_base() -> str:
    head = git("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if head.returncode == 0 and head.stdout.strip():
        return head.stdout.strip()
    for candidate in ("origin/main", "origin/master", "main", "master"):
        if git("rev-parse", "--verify", "--quiet", candidate).returncode == 0:
            return candidate
    raise SystemExit("base branch not found; pass it explicitly, e.g. pr_diff_summary.py origin/develop")


def format_delta(value: int) -> str:
    if value == 0:
        return r"$\color{#656d76}{\mathbf{0}}$"
    color = "#1f883d" if value > 0 else "#cf222e"
    sign = "+" if value > 0 else "−"
    return rf"$\color{{{color}}}{{\mathbf{{{sign}{abs(value)}}}}}$"


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else default_base()
    result = git("diff", "--numstat", f"{base}...HEAD")
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip())

    files = 0
    added = 0
    deleted = 0

    for line in result.stdout.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue

        files += 1
        added_text, deleted_text, _ = parts
        if added_text.isdigit():
            added += int(added_text)
        if deleted_text.isdigit():
            deleted += int(deleted_text)

    net = added - deleted
    print("| Files | Added | Deleted | Net |")
    print("| ---: | ---: | ---: | ---: |")
    print(f"| **{files}** | {format_delta(added)} | {format_delta(-deleted)} | {format_delta(net)} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
