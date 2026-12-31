"""페이지 본문 고치기의 규칙: 모델이 낸 고칠 곳을 본문에 반영하고, 합치고, 나눈다. DB는 모른다.

모델은 있는 본문을 다시 쓰지 않는다. 더할 줄 · 바꿀 줄 · 뺄 줄, 합칠 두 페이지, 옮길 소제목만 말하고 글을 옮기는 일은 여기서 한다.
그래서 적지 않은 줄은 한 글자도 바뀌지 않고, 합치거나 나눌 때 줄이 사라지지 않는다.
말한 줄이나 소제목을 본문에서 찾지 못하면 그것만 건너뛰지 않고 EditError로 그 일 전체를 받지 않는다."""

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


def merge(target: str, source: str, source_title: str) -> str:
    """source의 줄을 target에 옮긴 본문. 같은 소제목 아래로 모으고, target에 이미 있는 줄은 다시 넣지 않는다.

    source에서 소제목 없이 적힌 줄은, target에 소제목이 있으면 source의 제목을 소제목으로 삼아 넣는다 (남의 구역 끝에 섞이지 않게)."""
    out = target.split("\n")
    headed = any(_HEADING.match(x) for x in out)
    for heading, lines in _blocks(source):
        facts = [x for x in lines if x.strip()]
        if facts:
            _add(out, facts, heading or (f"## {source_title}" if headed else None))
    return "\n".join(out).strip("\n")


def split(current: str, parts: Sequence[tuple[Sequence[str], Sequence[str]]]) -> tuple[str, list[str]]:
    """새 페이지마다 (옮길 소제목들, 옮길 줄들)을 받아 (남는 본문, 새 페이지 본문들)을 돌려준다.

    소제목을 옮기면 그 아래 줄과 더 깊은 소제목이 함께 간다. 한 줄은 한 곳으로만 간다."""
    lines = current.split("\n")
    taken: set[int] = set()
    bodies: list[str] = []
    for headings, loose in parts:
        mine: set[int] = set()
        for h in headings:
            end = _section_end(lines, h)
            if end < 0:
                raise EditError(f"본문에 없는 소제목이다: {h[:80]}")
            mine.update(range(_heading_at(lines, h), end))
        mine.update(_find(lines, x) for x in loose)
        if mine & taken:
            raise EditError("같은 줄을 두 페이지로 옮기려 했다")
        taken |= mine
        body = "\n".join(lines[i] for i in sorted(mine)).strip("\n")
        if not has_facts(body):
            raise EditError("새 페이지로 옮길 줄이 없다")
        bodies.append(body)
    return _tidy([x for i, x in enumerate(lines) if i not in taken]), bodies


def _tidy(lines: list[str]) -> str:
    """줄을 옮기고 남은 본문: 아래에 줄이 하나도 남지 않은 소제목을 걷고, 겹친 빈 줄을 하나로 줄인다."""
    keep: list[str] = []
    for i, line in enumerate(lines):
        h = _HEADING.match(line)
        if h:
            end = next((j for j in range(i + 1, len(lines)) if (n := _HEADING.match(lines[j])) and len(n[1]) <= len(h[1])), len(lines))
            if not any(x.strip() and not _HEADING.match(x) for x in lines[i + 1 : end]):
                continue
        if line.strip() or (keep and keep[-1].strip()):
            keep.append(line)
    return "\n".join(keep).strip("\n")


def has_facts(body: str) -> bool:
    """소제목과 빈 줄 말고 남은 줄이 있는가."""
    return any(x.strip() and not _HEADING.match(x) for x in body.split("\n"))


def _blocks(body: str) -> list[tuple[str | None, list[str]]]:
    """본문을 (소제목 줄, 그 바로 아래 줄들)로 나눈다. 첫 소제목 앞의 줄은 소제목이 None이다."""
    out: list[tuple[str | None, list[str]]] = [(None, [])]
    for line in body.split("\n"):
        if _HEADING.match(line):
            out.append((line.strip(), []))
        else:
            out[-1][1].append(line)
    return out


def _heading_at(lines: list[str], under: str) -> int:
    m = _HEADING.match(under)
    want = " ".join((m[2] if m else under).split())
    return next(i for i, line in enumerate(lines) if (h := _HEADING.match(line)) and " ".join(h[2].split()) == want)
