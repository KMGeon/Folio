"""페이지 본문 고치기의 규칙: 모델이 낸 고칠 곳(LineEdit)을 본문에 반영한다. DB는 모른다.

모델은 있는 페이지의 본문을 다시 쓰지 않는다. 더할 줄, 바꿀 줄, 뺄 줄만 말하고 반영은 여기서 한다.
그래서 적지 않은 줄은 한 글자도 바뀌지 않는다. 고칠 줄을 본문에서 찾지 못하면 그 줄만 건너뛰지 않고 EditError로 그 쓰기 전체를 받지 않는다."""

from __future__ import annotations

import re
from collections.abc import Sequence

from folio_memory_server.providers.llm.schemas import LineEdit

_HEADING = re.compile(r"\s{0,3}(#{1,6})\s+(.*\S)\s*$")
_BULLET = re.compile(r"^[-*+•]\s+")


class EditError(ValueError):
    """고칠 곳을 본문에 반영할 수 없다 (찾을 줄이 없거나 새 줄이 비었다)."""


def apply(current: str, edits: Sequence[LineEdit]) -> str:
    """고친 뒤의 본문. 바뀐 것이 없으면(이미 있는 줄을 더하려 했다) 받은 본문을 그대로 돌려준다."""
    lines = current.split("\n")
    changed = False
    for e in edits:
        if e.op == "add":
            changed |= _add(lines, _new(e.new), e.under)
        elif e.op == "replace":
            i = _find(lines, e.old)
            lines[i : i + 1] = _new(e.new)
            changed = True
        else:
            del lines[_find(lines, e.old)]
            changed = True
    return "\n".join(lines).strip("\n") if changed else current


def _plain(line: str) -> str:
    """견줄 때의 줄: 빈칸은 하나로, 앞의 목록 표시는 뗀다."""
    return _BULLET.sub("", " ".join(line.split()))


def _new(text: str | None) -> list[str]:
    lines = [x.rstrip() for x in (text or "").split("\n") if x.strip()]
    if not lines:
        raise EditError("새 줄이 비었다")
    return lines


def _find(lines: list[str], old: str | None) -> int:
    """old와 같은 줄의 자리. 같은 줄이 여럿이면 첫 줄이다."""
    want = _plain(old or "")
    if not want:
        raise EditError("고칠 줄을 적지 않았다")
    for i, line in enumerate(lines):
        if _plain(line) == want:
            return i
    raise EditError(f"본문에 없는 줄이다: {(old or '')[:80]}")


def _add(lines: list[str], new: list[str], under: str | None) -> bool:
    """새 줄을 소제목 아래 끝에(소제목을 적지 않았으면 본문 끝에) 넣는다. 이미 있는 줄은 넣지 않는다."""
    have = {_plain(x) for x in lines}
    new = [x for x in new if _plain(x) not in have]
    if not new:
        return False
    at = len(lines)
    if under and under.strip():
        at = _section_end(lines, under)
        if at < 0:  # 없는 소제목: 본문 끝에 새로 만든다
            title = under.strip() if _HEADING.match(under) else f"## {under.strip()}"
            new, at = ["", title, *new], len(lines)
    while at > 0 and not lines[at - 1].strip():  # 끝의 빈 줄 앞에 붙인다
        at -= 1
    if at == 0 and new[0] == "":
        new = new[1:]
    lines[at:at] = new
    return True


def _section_end(lines: list[str], under: str) -> int:
    """그 소제목이 이끄는 구역이 끝나는 자리 (다음 같은 깊이나 더 얕은 소제목 앞). 소제목이 없으면 -1."""
    m = _HEADING.match(under)
    want = " ".join((m[2] if m else under).split())
    for i, line in enumerate(lines):
        h = _HEADING.match(line)
        if h and " ".join(h[2].split()) == want:
            depth = len(h[1])
            for j in range(i + 1, len(lines)):
                nxt = _HEADING.match(lines[j])
                if nxt and len(nxt[1]) <= depth:
                    return j
            return len(lines)
    return -1
