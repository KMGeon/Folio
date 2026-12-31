"""그날의 대화 고르기와 줄 읽기.

무엇을 셀지는 여기서만 정한다. 예약이 세는 것과 하루 작업이 읽는 것이 어긋나면 같은 날을 끝없이 다시 만든다."""

from __future__ import annotations

from collections.abc import Collection
from datetime import date, datetime
from itertools import chain
from zoneinfo import ZoneInfo

from sqlalchemy import BigInteger, ColumnElement, Subquery, and_, any_, cast, func, literal, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session, aliased

from folio_memory_server.db.models import Episode, RawLine, Worklog
from folio_memory_server.shared.mask import MASK
from folio_memory_server.worklog import clock

# Orca가 예약 실행을 시작할 때 지시 앞에 붙이는 문장 (SDK의 folio_memory.transcripts와 같은 값).
# Codex·Antigravity의 줄과 옛 줄은 예약 실행의 지시도 사용자 줄로 적혀 있어 이 문장으로 알아본다
ORCA_AUTOMATION = "[Orca sent this automation run."


def _readable() -> ColumnElement[bool]:
    """AI에게 보여도 되는 줄: 가리지 않았고, 통째로 가린 노트의 근거도 아니다.

    뺄 줄은 조회마다 한 번만 모은다. 통째로 가린 노트는 적은데, 줄마다 노트를 찾으면 매분 도는 예약이 몇 배 느려진다."""
    E, L = Episode, aliased(RawLine)
    source = and_(L.account == E.account, L.session_id == E.session_id, L.line_uuid == any_(E.source_line_uuids))
    return and_(RawLine.redacted_at.is_(None), RawLine.id.not_in(select(L.id).join(E, source).where(E.body == MASK)))


def _talks(start: datetime, end: datetime, tz: str) -> Subquery:
    """사람이 말한 대화와 그날 읽을 마지막 줄: (account, profile, day, session_id, last). 예약 실행은 _of_person으로 마저 뺀다.

    가린 줄과 통째로 가린 노트의 근거 줄은 읽지 않지만 사람이 말했다는 표시로는 센다: 지시 한 줄로 오래 돈 대화에서 그 줄만 빠져도 나머지 일은 남는다."""
    when = clock.line_when()
    day = clock.day_of(when, tz)
    last = func.max(RawLine.id).filter(_readable())
    return (
        select(RawLine.account, RawLine.profile, day.label("day"), RawLine.session_id, last.label("last"))
        .where(when >= start, when < end)
        .group_by(RawLine.account, RawLine.profile, day, RawLine.session_id)
        .having(func.bool_or(RawLine.role == "user"), last.is_not(None))
        .subquery()
    )


def _of_person(talks: Subquery) -> ColumnElement[bool]:
    """대화 전체의 첫 사용자 줄이 예약 실행의 지시가 아닌가. 대화마다 따로 찾으므로 다른 조건으로 거른 뒤에 본다."""
    L = aliased(RawLine)
    first_said = (
        select(func.ltrim(L.text, " \t\r\n"))
        .where(L.account == talks.c.account, L.session_id == talks.c.session_id, L.role == "user")
        .order_by(func.coalesce(L.ts, L.received_at), L.id)
        .limit(1)
        .correlate(talks)
        .scalar_subquery()
    )
    return ~first_said.startswith(ORCA_AUTOMATION, autoescape=True)


def between(
    s: Session, account: str, profile: str | None, first: date, last: date, zone: ZoneInfo
) -> dict[tuple[str, date], dict[str, int]]:
    """(칸, 날) → 그날 셀 대화와 읽을 마지막 줄의 id. first부터 last까지 한 번에 찾고, 칸을 비우면 모든 칸을 본다."""
    talks = _talks(clock.day_range(first, zone)[0], clock.day_range(last, zone)[1], zone.key)
    c = talks.c
    mine = [c.account == account] + ([c.profile == profile] if profile else [])
    out: dict[tuple[str, date], dict[str, int]] = {}
    for name, day, session, line in s.execute(select(c.profile, c.day, c.session_id, c.last).where(*mine, _of_person(talks))):
        out.setdefault((name, day), {})[session] = line
    return out


def conversations(s: Session, account: str, profile: str, day: date, zone: ZoneInfo) -> dict[str, int]:
    """그날 셀 대화 → 읽을 마지막 줄의 id."""
    return between(s, account, profile, day, day, zone).get((profile, day), {})


def unread_days(s: Session, since: datetime, until: datetime, tz: str) -> list[tuple[str, str, date]]:
    """읽지 않은 줄이 있는 대화가 하나라도 있는 (계정, 칸, 날). 설치 전체를 본다."""
    talks = _talks(since, until, tz)
    c, W = talks.c, Worklog
    read = cast(W.read.op("->>")(c.session_id), BigInteger)
    rows = s.execute(
        select(c.account, c.profile, c.day)
        .distinct()
        .outerjoin(W, and_(W.account == c.account, W.profile == c.profile, W.span == "day", W.day == c.day))
        .where(c.last > func.coalesce(read, 0), _of_person(talks))
        .order_by(c.day, c.account, c.profile)
    )
    return [(account, profile, day) for account, profile, day in rows]


def read(s: Session, account: str, profile: str, day: date, zone: ZoneInfo, sessions: Collection[str]) -> list[dict]:
    """그 대화들의 그날 줄. 먼저 시작한 대화부터, 대화 안은 시각 순서다. n은 AI에게 보이는 줄 번호, at은 '시:분'이다."""
    when = clock.line_when()
    start, end = clock.day_range(day, zone)
    L = RawLine
    rows = s.execute(
        select(L.id, L.session_id.label("conversation"), L.tool, L.agent, L.repo, L.role, L.text, when.label("when"))
        .where(L.account == account, L.profile == profile, L.session_id.in_(sessions), when >= start, when < end, _readable())
        .order_by(when, L.id)
    ).mappings()
    talks: dict[str, list[dict]] = {}
    for r in rows:
        talks.setdefault(r["conversation"], []).append({**r, "at": r["when"].astimezone(zone).strftime("%H:%M")})
    return [{"n": n, **ln} for n, ln in enumerate(chain.from_iterable(talks.values()), 1)]


def still_there(s: Session, account: str, profile: str, ids: list[int]) -> bool:
    """읽은 줄이 지금도 모두 읽을 수 있는 줄인가. 읽는 사이에 가리거나 지웠으면 거짓이다."""
    mine = [RawLine.account == account, RawLine.profile == profile, RawLine.id == any_(literal(ids, ARRAY(BigInteger)))]
    return s.scalar(select(func.count()).select_from(RawLine).where(*mine, _readable())) == len(ids)
