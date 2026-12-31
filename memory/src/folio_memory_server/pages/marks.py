"""노트 처리 표시(memory_episode_marks)의 규칙: 보류한 까닭과 횟수, 다시 읽는 때, 닫는 때, 표시 쓰기.

드림이 노트마다 하나를 남긴다: used(페이지에 반영) · kept(일회성) · held(보류).
보류는 끝이 있다. 다음 드림이면 풀리는 까닭(`SOON`)은 다음 드림이, 나머지는 `HELD_WAIT` 뒤에 다시 읽고,
`HELD_LIMIT`번 보류되면 닫아서 더는 모델에 보내지 않는다. 닫힌 노트도 검색에는 그대로 나온다."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import NamedTuple

from sqlalchemy import ColumnElement, and_, delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import EpisodeMark
from folio_memory_server.db.pool import affected

HELD_LIMIT = 3  # 한 노트를 보류하는 횟수. 이만큼 보류되면 닫아서 더는 모델에 보내지 않는다
HELD_WAIT = timedelta(days=1)  # 보류한 노트를 다시 읽기까지
# 보류한 까닭 → 다음 드림에 알려 주는 말
WHY_HELD = {
    "unsure": "확신이 없다고 답했다",
    "missed": "답에서 이 노트를 빠뜨렸다",
    "page_full": "쓰면 그 페이지 본문이 6,000자를 넘었다",
    "waits_split": "그 페이지를 나누는 카드를 함께 냈다",
    "page_changed": "쓰는 사이에 그 페이지가 바뀌었다",
    "page_taken": "같은 실행이 그 페이지를 이미 고쳤다",
    "bad_name": "페이지 이름이 규칙에 맞지 않았다",
    "bad_edit": "고칠 곳을 본문에 반영하지 못했다 (old는 본문의 줄을 글자 그대로 적고, 있는 페이지는 edits로만 고친다)",
    "unseen": "본문을 보지 못한 페이지를 고치려 했다",
}
# 다음 드림이면 풀리는 까닭: 이 드림이 쓴 것과 카드가 반영되면 사정이 달라지므로 하루를 기다리지 않는다
SOON = ("page_full", "waits_split", "page_changed", "page_taken", "unseen", "bad_edit")
PINNED = "pinned"  # 고정한 페이지의 노트라 일회성으로 둔 표시의 까닭. 고정을 풀면 이 표시를 지워 다시 읽힌다


def closed() -> ColumnElement[bool]:
    """닫힌 보류 표시의 조건: 더는 저절로 다시 읽지 않는다."""
    return and_(EpisodeMark.outcome == "held", EpisodeMark.tries >= HELD_LIMIT)


def soon() -> ColumnElement[bool]:
    """다음 드림이 바로 다시 읽을 보류 표시의 조건."""
    return and_(EpisodeMark.outcome == "held", EpisodeMark.tries < HELD_LIMIT, EpisodeMark.reason.in_(SOON))


class Hold(NamedTuple):
    """노트 하나를 보류한 까닭과, 그 까닭이 된 페이지."""

    reason: str  # WHY_HELD의 키
    page_id: int | None = None


def mark(
    s: Session,
    episode_id: int,
    outcome: str,
    page_id: int | None,
    page_version: int | None,
    run_id: uuid.UUID,
    reason: str | None = None,
    about_page_id: int | None = None,
) -> None:
    """표시 하나를 남긴다. 보류였던 노트가 반영되거나 일회성이 되면 보류 표시를 먼저 지운다 (DB가 함께 두지 못하게 한다)."""
    if outcome != "held":
        s.execute(delete(EpisodeMark).where(EpisodeMark.episode_id == episode_id, EpisodeMark.outcome == "held"))
    s.execute(
        pg_insert(EpisodeMark)
        .values(
            episode_id=episode_id,
            outcome=outcome,
            page_id=page_id,
            page_version=page_version,
            run_id=run_id,
            reason=reason,
            about_page_id=about_page_id,
        )
        .on_conflict_do_nothing()
    )


def reread_after_unpin(s: Session, page_id: int) -> int:
    """고정을 푼 페이지 때문에 일회성으로 두었던 노트의 표시를 지운다. 표시가 없으면 다음 드림이 새 노트처럼 읽는다."""
    done = s.execute(
        delete(EpisodeMark).where(EpisodeMark.outcome == "kept", EpisodeMark.reason == PINNED, EpisodeMark.about_page_id == page_id)
    )
    return affected(done)
