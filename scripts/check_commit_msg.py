#!/usr/bin/env python3
"""커밋 제목과 PR 제목이 '갈래(폴더): 요약' 모양인지 본다.

    python3 scripts/check_commit_msg.py .git/COMMIT_EDITMSG   # 커밋 훅
    python3 scripts/check_commit_msg.py --title "feat: ..."   # PR 제목 (CI)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TYPES = ("feat", "fix", "refactor", "perf", "docs", "test", "style", "build", "ci", "chore", "revert")
TITLE = re.compile(rf"^({'|'.join(TYPES)})(\([a-z0-9][a-z0-9,._-]*\))?!?: \S")
# git 이 스스로 짓는 제목과, 나중에 합쳐질 임시 커밋
GENERATED = re.compile(r'^(Merge |Revert "|fixup! |squash! |amend! )')


def problem(title: str, *, allow_generated: bool) -> str | None:
    if allow_generated and GENERATED.match(title):
        return None
    if TITLE.match(title):
        return None
    return f"제목이 규칙과 다릅니다: {title!r}\n  모양: feat(memory): 무엇을 어떻게 한다\n  갈래: {' · '.join(TYPES)}"


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "--title":
        found = problem(argv[1], allow_generated=False)
    elif len(argv) == 1:
        lines = Path(argv[0]).read_text("utf-8").splitlines()
        title = next((line for line in lines if line.strip() and not line.startswith("#")), "")
        # 빈 메시지는 git 이 스스로 멈춘다
        found = problem(title, allow_generated=True) if title else None
    else:
        print(__doc__)
        return 2
    if found:
        print(found)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
