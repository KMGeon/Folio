"""두 글을 줄로 견줘 바뀐 줄만 고른다. 페이지와 브리프는 줄 하나가 사실 하나라, 화면도 줄 단위로 보인다."""

from __future__ import annotations

from collections.abc import Iterator
from difflib import SequenceMatcher
from typing import TypedDict

SAME_LINE = 0.3  # 낱말이 이만큼 겹치면 한 줄을 고친 것으로 본다. 덜 겹치면 뺀 줄과 더한 줄이다


class LineChange(TypedDict):
    """before만 있으면 뺀 줄, after만 있으면 더한 줄, 둘 다 있으면 고친 줄."""

    before: str | None
    after: str | None


def changed_lines(before: str, after: str) -> list[LineChange]:
    """바뀐 줄을 본문 차례대로. 빈 줄과, 글은 그대로이고 자리만 옮긴 줄은 뺀다."""
    a, b = _lines(before), _lines(after)
    blocks = [(a[i1:i2], b[j1:j2]) for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]
    moved = {x for gone, _ in blocks for x in gone} & {x for _, new in blocks for x in new}
    out: list[LineChange] = []
    for gone, new in blocks:
        out += _pair([x for x in gone if x not in moved], [x for x in new if x not in moved])
    return out


def _lines(body: str) -> list[str]:
    return [x.rstrip() for x in body.split("\n") if x.strip()]


def _pair(gone: list[str], new: list[str]) -> Iterator[LineChange]:
    """뺀 줄마다 그 뒤의 가장 비슷한 새 줄을 짝으로 찾는다. 짝 사이의 새 줄은 더한 줄이다."""
    at = 0
    for line in gone:
        best = max(range(at, len(new)), key=lambda j: _alike(line, new[j]), default=None)
        if best is None or not (len(gone) == len(new) == 1 or _alike(line, new[best]) >= SAME_LINE):
            yield LineChange(before=line, after=None)
            continue
        yield from (LineChange(before=None, after=x) for x in new[at:best])
        yield LineChange(before=line, after=new[best])
        at = best + 1
    yield from (LineChange(before=None, after=x) for x in new[at:])


def _alike(a: str, b: str) -> float:
    """겹치는 낱말의 비율 (0~1). 줄 머리의 '-'는 어느 줄에나 있어 세지 않는다."""
    x, y = set(a.split()) - {"-", "*"}, set(b.split()) - {"-", "*"}
    return 2 * len(x & y) / (len(x) + len(y)) if x or y else 0.0
