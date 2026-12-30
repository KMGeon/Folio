"""나 프로필의 규칙: 줄을 올리고, 고치고, 내리고, 본문으로 만든다. DB는 모른다 (저장은 profile_store.py).

여기서 프로필은 공용 브리프에 담는 "나"다. 기억의 칸을 고르는 profile(personal·work)은 profile.py가 정한다.

모델은 무엇을 하고 싶은지(ProfileOp)만 말한다. 받을지는 근거 노트의 origin과 session_id로 여기서 정한다:
직접 한 말은 바로 올리고, 짐작은 서로 다른 세션 3개에서 나와야 올린다."""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from folio_memory_server.providers.llm.schemas import PROFILE_LIMIT, PROFILE_LINE_MAX, ProfileOp, ProfileSection

SESSIONS_TO_TRUST = 3  # 짐작을 올리는 데 필요한 서로 다른 세션 수
SHOWN_OTHERS = 200  # 올라간 줄 말고 드림에 보여 주는 줄 수 (근거가 최근인 것부터)
TITLES: dict[ProfileSection, str] = {"me": "나", "preference": "선호", "correction": "교정받은 것"}
STATUSES = ("active", "candidate", "demoted", "removed", "replaced")  # 같은 본문이 여럿이면 앞의 것을 쓴다

_HEADING = re.compile(r"\s{0,3}(#{1,6})\s+(.+)")
_BULLET = re.compile(r"^(?:[-*+•] )+")


@dataclass(frozen=True)
class Note:
    """근거 노트. 어떤 노트가 근거가 될 수 있는지는 부르는 쪽이 거른다."""

    id: int
    origin: str | None
    session_id: str | None
    at: datetime


@dataclass(eq=False)
class Line:
    section: ProfileSection
    body: str
    origin: str
    status: str
    evidence_at: datetime
    id: int | None = None  # 아직 저장하지 않았으면 None
    replaced_by: Line | None = None
    notes: dict[int, Note] = field(default_factory=dict)


# ── 글과 줄 ──


def clean(text: str) -> str:
    """한 줄로 만들고 앞의 목록 표시를 뗀다. 글자가 없으면 빈 글."""
    body = _BULLET.sub("", " ".join(text.split()))
    return body if re.search(r"\w", body) else ""


def render(lines: Sequence[Line]) -> str:
    """올라간 줄을 구역 순서대로, 구역 안에서는 만든 순서대로 적은 본문."""
    out: list[str] = []
    for section, title in TITLES.items():
        mine = [f"- {x.body}" for x in lines if x.status == "active" and x.section == section]
        if mine:
            out += [f"## {title}", *mine]
    return "\n".join(out)


def parse(text: str) -> list[tuple[ProfileSection, str]]:
    """사람이 쓴 글 → (구역, 줄). 아는 제목은 구역이 되고, 모르는 제목은 잃지 않게 줄 앞에 붙인다 (구역은 선호).

    아는 구역을 감싼 제목("# 내 프로필")은 붙이지 않는다. 붙이면 모든 줄이 다른 줄이 된다.
    아래에 아무것도 없는 모르는 제목은 그 제목이 한 줄이다."""
    known: dict[str, ProfileSection] = {title: section for section, title in TITLES.items()}
    path: list[tuple[int, str]] = []  # 지금 줄을 감싼 제목들 (깊이, 글)
    out: list[tuple[ProfileSection, str]] = []
    empty = False  # 마지막 제목 아래에 아직 아무것도 없다

    def put(body: str) -> None:
        inner = path
        section: ProfileSection = "preference"
        for i, (_, title) in enumerate(path):
            if title in known:
                section, inner = known[title], path[i + 1 :]
        prefix = " > ".join(title for _, title in inner)
        out.append((section, f"{prefix}: {body}" if prefix else body))

    def close() -> None:
        _, title = path.pop()
        if title not in known:
            put(title)

    for raw in text.splitlines():
        m = _HEADING.match(raw)
        if m and (title := clean(m[2])):
            depth = len(m[1])
            if empty and path[-1][0] >= depth:
                close()
            path = [*(h for h in path if h[0] < depth), (depth, title)]
            empty = True
        elif body := clean(raw):
            put(body)
            empty = False
    if empty:
        close()
    return out


def find(lines: Sequence[Line], body: str) -> Line | None:
    """본문이 같은 줄 (대소문자는 가리지 않는다)."""
    same = [x for x in lines if x.body.casefold() == body.casefold()]
    return min(same, key=lambda x: STATUSES.index(x.status), default=None)


def shown(lines: Sequence[Line]) -> list[dict]:
    """드림에 보여 줄 줄. 바뀐 줄은 빼고, 올라간 줄은 모두, 나머지는 최근 것만."""
    others = [x for x in lines if x.status not in ("active", "replaced")]
    recent = sorted(others, key=lambda x: x.evidence_at, reverse=True)[:SHOWN_OTHERS]
    return [
        {"id": x.id, "section": x.section, "status": x.status, "origin": x.origin, "body": x.body}
        for x in lines
        if x.status == "active" or x in recent
    ]


# ── 드림이 고치기 ──


def apply_ops(lines: list[Line], ops: Sequence[ProfileOp], notes: Mapping[int, Note], fresh: Collection[int]) -> None:
    """드림의 답을 줄에 반영한다. notes: 근거가 될 수 있는 노트, fresh: 이번에 처음 읽은 노트 id.

    처음 읽은 노트가 근거에 없는 op는 버린다. 보류 노트는 드림마다 다시 읽혀, 받으면 프로필이 저절로 흔들린다."""
    for op in ops:
        said = [notes[i] for i in dict.fromkeys(op.episode_ids) if i in notes]
        if op.op != "merge" and any(n.id in fresh for n in said):
            _apply(lines, op, said, fresh)
    for op in ops:
        if op.op == "merge" and len(render(lines)) > PROFILE_LIMIT:
            _merge(lines, op)
    fit(lines)


def _apply(lines: list[Line], op: ProfileOp, said: list[Note], fresh: Collection[int]) -> None:
    old = None
    if op.op != "add":
        old = next((x for x in lines if x.id is not None and [x.id] == op.line_ids), None)
        if old is None or old.status == "replaced":
            return
        # 사용자가 한 말을 고치거나 사람이 지운 줄을 되살리려면, 그 뒤에 사용자가 새로 말해야 한다
        locked = old.status == "removed" or (op.op == "revise" and old.origin == "user")
        if locked and not _said_since(old, said, fresh):
            return
        if op.op == "support":
            _back(lines, old, said, fresh)
            return
    body, section = clean(op.body or ""), old.section if old else op.section
    if not body or len(body) > PROFILE_LINE_MAX or section is None:
        return
    new = find(lines, body)
    if new is not None and new.status in ("removed", "replaced"):
        if not _said_since(new, said, fresh):  # 지웠거나 고쳐 말한 옛말은 짐작으로 돌아오지 않는다
            return
        if new.status == "replaced":  # 바뀐 이력은 두고 새 줄로 쓴다
            new = None
    if new is None:
        new = Line(section, body, "inferred", "candidate", max(n.at for n in said))
        lines.append(new)
    if old is not None and old is not new:
        if _words(said, fresh):
            _close_rival(lines, old, new)
        for x in lines:  # 후보를 또 고쳐 쓰면, 그 후보를 기다리던 줄도 새 줄을 기다린다
            if x is old or (x.replaced_by is old and x.status != "replaced"):
                x.replaced_by = new
        new.replaced_by = None
    _back(lines, new, said, fresh)


def _words(said: Sequence[Note], fresh: Collection[int]) -> list[datetime]:
    """사용자가 직접 말한 때. 새로 읽은 노트만 친다. 예전에 한 말을 새 짐작에 붙여도 짐작이다."""
    return [n.at for n in said if n.origin == "user" and n.id in fresh]


def _said_since(line: Line, said: Sequence[Note], fresh: Collection[int]) -> bool:
    """이 줄(바뀌었으면 대신한 줄)의 마지막 근거보다 나중에 사용자가 새로 말했나. 늦게 올라온 옛말로 새 말을 되돌리지 않는다."""
    while line.status == "replaced" and line.replaced_by is not None:
        line = line.replaced_by
    return any(at >= line.evidence_at for at in _words(said, fresh))


def _close_rival(lines: list[Line], line: Line, winner: Line) -> None:
    """사용자가 이 줄을 정했다(winner로 바꿈, 또는 그대로 둠): 이 줄을 대신하려고 기다리던 후보들을 닫는다.

    열어 두면 정하기 전에 모은 세션에 짐작 하나만 더해져도 옛말이 함께 올라간다."""
    rival, line.replaced_by = line.replaced_by, None
    if rival is None or rival is winner or rival.status != "candidate":
        return
    for x in lines:
        if x is rival or (x.replaced_by is rival and x.status == "candidate"):
            x.status, x.replaced_by = "replaced", winner
        elif x.replaced_by is rival and x.status != "replaced":
            x.replaced_by = None


def _back(lines: list[Line], line: Line, said: Sequence[Note], fresh: Collection[int]) -> None:
    """근거를 잇고, 자격이 되면 올린다. 한 번 올라갔던 줄(내려감·지움)은 새 근거로 바로 돌아온다."""
    line.notes.update({n.id: n for n in said})
    words = _words(said, fresh)
    if words:
        line.evidence_at = max(words + ([line.evidence_at] if line.origin == "user" else []))
        line.origin = "user"
        _close_rival(lines, line, line)
    elif line.origin == "inferred":  # 사용자의 말은 그 말을 한 때로 센다. 짐작이 뒤따라도 새로워지지 않는다
        line.evidence_at = max(line.evidence_at, *(n.at for n in said))
    waiting = [x for x in lines if x.replaced_by is line and x.status != "replaced"]
    if line.status == "candidate" and line.origin == "inferred":
        sessions = {n.session_id for n in line.notes.values() if n.session_id}
        if len(sessions) < SESSIONS_TO_TRUST or any(x.origin == "user" or x.status == "removed" for x in waiting):
            return
    line.status = "active"
    for x in waiting:
        if x.status != "removed" and (words or x.origin == "inferred"):
            x.status = "replaced"


def _merge(lines: list[Line], op: ProfileOp) -> None:
    """비슷한 줄을 한 줄로. 짐작이 사용자의 말에 섞이지 않게 출처가 같은 줄끼리만 합친다."""
    old = [x for x in lines if x.id in op.line_ids and x.status == "active"]
    body = clean(op.body or "")
    if len(old) < 2 or len(old) != len(set(op.line_ids)) or len({x.origin for x in old}) > 1:
        return
    if not body or len(body) > PROFILE_LINE_MAX or len(body) >= sum(len(x.body) for x in old):
        return
    new = find(lines, body)
    if new is None:
        new = Line(old[0].section, body, old[0].origin, "active", old[0].evidence_at)
        lines.append(new)
    elif new not in old:
        return
    for x in old:
        new.notes.update(x.notes)
        new.evidence_at = max(new.evidence_at, x.evidence_at)
        if x is not new:
            x.status, x.replaced_by = "replaced", new


def fit(lines: Sequence[Line]) -> None:
    """한도를 넘으면 내린다: 혼자서도 넘치는 줄 → 마지막 근거가 오래된 짐작 → 오래된 사용자의 말."""
    up = [x for x in lines if x.status == "active"]
    order = sorted(
        reversed(up),  # 때가 같으면 뒤의 줄부터
        key=lambda x: (len(render([x])) <= PROFILE_LIMIT, x.origin == "user", x.evidence_at),
    )
    for x in order:
        if len(render(up)) <= PROFILE_LIMIT:
            return
        x.status = "demoted"


# ── 사람이 고치기 ──


def align(lines: list[Line], text: str, now: datetime) -> None:
    """사람이 고친 글에 줄을 맞춘다: 없어진 줄은 지움, 새 줄은 사용자의 말, 그대로인 줄은 출처와 근거를 지킨다.

    한도를 넘어도 내리지 않는다. 받을지는 부르는 쪽이 정한다."""
    kept: list[Line] = []
    for section, body in parse(text):
        line = find([x for x in lines if x.body == body and x.status != "replaced"], body)
        if line is None:
            line = Line(section, body, "user", "active", now)
            lines.append(line)
        elif line.status != "active":
            line.origin, line.status, line.evidence_at = "user", "active", now
        line.section = section
        _close_rival(lines, line, line)
        kept.append(line)
    for x in lines:
        if x.status == "active" and x not in kept:
            x.status, x.evidence_at = "removed", now
