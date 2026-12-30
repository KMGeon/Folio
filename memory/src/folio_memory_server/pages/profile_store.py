"""나 프로필의 저장: 줄 표(memory_profile_lines)와 공용 브리프를 한 트랜잭션에서 함께 고친다. 규칙은 profile_lines.py.

줄이 하나라도 있으면 공용 본문은 늘 올라간 줄로 만든 글이다. 줄이 하나도 없는데 공용 본문이 있으면 아직 옮기지 않은,
사람이 쓴 브리프다. 그때는 드림이 본문도 줄도 쓰지 않는다 (줄을 하나라도 쓰면 다음 드림이 옮긴 것으로 안다).

공용 칸을 쓰는 쪽은 모두 먼저 briefs.lock을 잡고, 그 뒤에 줄과 본문을 읽는다."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from sqlalchemy import exists, func, insert, select
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Brief, Card, Episode, ProfileEvidence, ProfileLine
from folio_memory_server.pages import briefs, profile_lines
from folio_memory_server.pages.profile_lines import Line, Note
from folio_memory_server.pages.schemas import SHARED
from folio_memory_server.providers.llm.schemas import PROFILE_LIMIT, ProfileOp

PROFILE = "personal"  # 프로필은 이 칸의 노트에서만 나온다: 다른 칸의 노트가 섞이지 않게


def load(s: Session, account: str) -> list[Line]:
    """이 계정의 줄 전부 (이력 포함), 만든 순서대로."""
    rows = s.scalars(select(ProfileLine).where(ProfileLine.account == account).order_by(ProfileLine.id)).all()
    lines: dict[int, Line] = {}
    for r in rows:
        values: dict[str, Any] = {k: getattr(r, k) for k in ("id", "section", "body", "origin", "status", "evidence_at")}
        lines[r.id] = Line(**values)
    for r in rows:
        if r.replaced_by is not None:
            lines[r.id].replaced_by = lines[r.replaced_by]
    pairs = (
        select(ProfileEvidence.line_id, Episode)
        .join(Episode, Episode.id == ProfileEvidence.episode_id)
        .join(ProfileLine, ProfileLine.id == ProfileEvidence.line_id)
        .where(ProfileLine.account == account)
    )
    for line_id, e in s.execute(pairs):
        lines[line_id].notes[e.id] = _note(e)
    return list(lines.values())


def save(s: Session, account: str, lines: Sequence[Line]) -> None:
    rows = {r.id: r for r in s.scalars(select(ProfileLine).where(ProfileLine.account == account))}
    for x in lines:
        if x.id is None:
            row = ProfileLine(account=account, section=x.section, body=x.body, origin=x.origin, status=x.status, evidence_at=x.evidence_at)
            s.add(row)
            s.flush()  # 번호가 본문의 순서라 하나씩 받는다
            x.id = row.id
            rows[row.id] = row
    for x in lines:
        row = rows[x.id or 0]
        row.section, row.origin, row.status, row.evidence_at = x.section, x.origin, x.status, x.evidence_at
        row.replaced_by = x.replaced_by.id if x.replaced_by else None
    s.flush()
    mine = select(ProfileEvidence.line_id, ProfileEvidence.episode_id).join(ProfileLine, ProfileLine.id == ProfileEvidence.line_id)
    have = {tuple(r) for r in s.execute(mine.where(ProfileLine.account == account))}
    new = [{"line_id": x.id, "episode_id": n} for x in lines for n in x.notes if (x.id, n) not in have]
    if new:
        s.execute(insert(ProfileEvidence), new)


def publish(s: Session, account: str, lines: Sequence[Line], *, title: str, reason: str, run_id: uuid.UUID | None = None) -> bool:
    """줄로 만든 본문이 지금 공용 브리프와 다르면 새 판을 쓴다. 누가 고쳤는지는 반영된 카드 한 장으로 남긴다."""
    body, now = profile_lines.render(lines), briefs.current(s, account, SHARED)
    if body == (now.body if now else ""):
        return False
    version = now.version if now else 0
    card = (
        insert(Card)
        .values(
            account=account,
            profile=PROFILE,
            run_id=run_id,
            kind="brief_edit",
            title=title,
            reason=reason,
            payload={"scope": SHARED, "body": body},
            base_version=version,
            status="applied",
            decided_at=func.now(),
        )
        .returning(Card.id)
    )
    s.execute(insert(Brief).values(account=account, scope=SHARED, body=body, version=version + 1, card_id=s.scalar(card)))
    return True


def editable(s: Session, account: str) -> list[Line] | None:
    """드림이 고칠 수 있는 줄. 사람이 쓴 브리프를 아직 옮기지 않았으면 None."""
    lines, now = load(s, account), briefs.current(s, account, SHARED)
    return None if not lines and now is not None and now.body.strip() else lines


def started(s: Session, account: str) -> bool:
    """프로필 줄이 있나 (후보뿐이어도). 있으면 공용 칸은 줄로 다시 적히고 한도가 PROFILE_LIMIT다."""
    return bool(s.scalar(select(exists().where(ProfileLine.account == account))))


def dream_edit(
    s: Session,
    account: str,
    run_id: uuid.UUID,
    ops: Sequence[ProfileOp],
    read: Mapping[int, str],
    fresh: Collection[int],
    shown: Mapping[int, str],
) -> bool:
    """드림의 답을 반영한다. read·shown: 모델이 읽은 노트와 줄의 그때 글. 노트 표시와 같은 트랜잭션에서 부른다.

    모델이 답하는 동안 사람이 고쳤을 수 있어, 잠근 뒤에 줄을 다시 읽고 그 위에 얹는다.
    그사이 글이 바뀐(가린) 노트나 줄을 든 op는 버린다. 그 말로 쓴 새 글에 가린 말이 남는다."""
    if not ops:
        return False
    briefs.lock(s, account, SHARED)
    lines = editable(s, account)
    if lines is None:
        return False
    # 근거는 이번에 읽은 노트만. 옛 노트의 번호는 페이지마다 보이지만 글은 보이지 않아, 모델이 섞으면 세션 수가 부푼다
    want = {i for op in ops for i in op.episode_ids if i in read}
    found = s.scalars(select(Episode).where(Episode.id.in_(want), Episode.account == account, Episode.profile == PROFILE)).all()
    masked = {e.id for e in found if read[e.id] != e.body}
    now = {x.id: x.body for x in lines}
    good = [op for op in ops if not masked & set(op.episode_ids) and all(shown.get(i) == now.get(i) for i in op.line_ids)]
    notes = {e.id: _note(e) for e in found if e.origin != "automation"}
    profile_lines.apply_ops(lines, good, notes, fresh)
    save(s, account, lines)
    return publish(s, account, lines, title="나 프로필", reason="새 노트에서 고침", run_id=run_id)


class TooLong(ValueError):
    """사람이 쓴 글이 나 프로필에 다 들어가지 않는다. 일부만 남기지 않고 아무것도 쓰지 않는다."""


def person_edit(s: Session, account: str, body: str) -> str:
    """사람이 고친 공용 본문에 줄을 맞추고, 저장할 본문을 돌려준다. 옮기기 전(줄이 없음)이면 쓴 글 그대로다.

    한도를 넘으면 TooLong. 제목이 줄마다 붙어 쓴 글보다 길어질 수 있어, 줄로 다시 적은 길이로 잰다."""
    lines = load(s, account)
    if not lines:
        return body
    profile_lines.align(lines, body, s.execute(select(func.now())).scalar_one())
    out = profile_lines.render(lines)
    if (over := len(out) - PROFILE_LIMIT) > 0:
        raise TooLong(
            f"나 프로필은 {PROFILE_LIMIT:,}자까지입니다. 줄로 정리하면 {len(out):,}자라 {over:,}자 넘습니다. 줄여서 다시 저장해 주세요"
        )
    save(s, account, lines)
    return out


def _note(e: Episode) -> Note:
    return Note(e.id, e.origin, e.session_id, e.occurred_at or e.received_at)
