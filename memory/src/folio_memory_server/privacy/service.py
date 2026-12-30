"""가리기와 지우기. DB 가드는 folio.redact / folio.purge 안에서만 연다.

가리기는 메모 하나에서 시작해 그 글이 옮겨 적힌 곳을 끝까지 따라간다: 메모 → 페이지(합치기·나누기·공용 승격으로
이어진 페이지까지)와 그 이력 → 드림 실행 요약·카드 → 그 뒤에 쓰인 브리프·스탠드업, 그리고 메모가 나온 대화 원문.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from folio_memory_server.db.models import (
    Brief,
    Card,
    Chunk,
    Episode,
    EpisodeMark,
    Page,
    PageHistory,
    RawLine,
    Run,
    SessionExtract,
    Standup,
)
from folio_memory_server.ingest import chunks
from folio_memory_server.pages.schemas import BRIEF_LIMIT
from folio_memory_server.providers.llm.schemas import MAX_CURRENT
from folio_memory_server.shared import metering

MASK = "[가림]"
MAX_SUMMARY = 200  # DB 한도. 짧은 문구를 가리면 글이 길어질 수 있어 본문·요약·브리프는 한도에서 자른다


def _derived_pages(s: Session, account: str, episode_id: int) -> list[Page]:
    """메모가 들어간 페이지와, 거기서 글이 옮겨 간 페이지 전부 (합쳐져 없어진 페이지도).

    합치기·승격은 merged_into로, 나누기는 같은 카드로 만든 이력(card_id)으로 이어진다. 근거 표시(marks)는 옮겨 가지 않는다.
    """
    found: set[int] = set()
    todo = {i for i in s.scalars(select(EpisodeMark.page_id).where(EpisodeMark.episode_id == episode_id)) if i is not None}
    while todo:
        found |= todo
        cards = select(PageHistory.card_id).where(PageHistory.page_id.in_(todo), PageHistory.card_id.is_not(None))
        linked = {i for i in s.scalars(select(Page.merged_into).where(Page.id.in_(todo))) if i is not None}
        linked |= set(s.scalars(select(PageHistory.page_id).where(PageHistory.card_id.in_(cards))))
        todo = linked - found
    return list(s.scalars(select(Page).where(Page.account == account, Page.id.in_(found)).order_by(Page.id)))


def _mask_json(value: Any, mask: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, list):
        return [_mask_json(v, mask) for v in value]
    if isinstance(value, dict):  # type·slug는 페이지를 가리키는 이름이라 바꾸면 카드가 엉뚱한 곳을 가리킨다
        return {k: v if k in ("type", "slug") else _mask_json(v, mask) for k, v in value.items()}
    return value


def _mask_rows(s: Session, rows, columns: dict[str, int | None], mask: Callable[[str], str]) -> None:
    """행마다 문구가 든 칸만 고친다. columns: 칸 이름 → 글자 수 한도 (없으면 None)."""
    for row in rows:
        for name, limit in columns.items():
            old = getattr(row, name)
            new = _mask_json(old, mask)
            if new != old:
                setattr(row, name, new[:limit] if limit and isinstance(new, str) else new)


def _mask_copies(s: Session, e: Episode, page_ids: list[int], mask: Callable[[str], str]) -> None:
    """페이지 이력과, 드림이 이 메모를 읽고 쓴 다른 글."""
    history = list(s.scalars(select(PageHistory).where(PageHistory.page_id.in_(page_ids))))
    _mask_rows(s, history, {"change": None, "previous_current": MAX_CURRENT}, mask)
    marked = s.scalars(select(EpisodeMark.run_id).where(EpisodeMark.episode_id == e.id, EpisodeMark.run_id.is_not(None)))
    run_ids = {*marked, *(h.run_id for h in history if h.run_id)}
    card_ids = {h.card_id for h in history if h.card_id}
    _mask_rows(s, s.scalars(select(Run).where(Run.id.in_(run_ids))), {"summary": None, "error": None}, mask)
    # 아직 반영하지 않은 카드는 모두 본다: 승인하면 가린 문구가 페이지로 되돌아온다
    cards = select(Card).where(Card.account == e.account, or_(Card.id.in_(card_ids), Card.run_id.in_(run_ids), Card.status == "pending"))
    _mask_rows(s, s.scalars(cards), {"title": None, "reason": None, "payload": None}, mask)
    # 브리프와 스탠드업에는 어느 메모에서 왔는지가 다 남지 않는다. 메모가 들어온 뒤에 쓴 것을 모두 본다
    briefs = select(Brief).where(Brief.account == e.account, Brief.approved_at >= e.received_at)
    _mask_rows(s, s.scalars(briefs), {"body": BRIEF_LIMIT}, mask)
    standups = select(Standup).where(Standup.account == e.account, func.greatest(Standup.generated_at, Standup.edited_at) >= e.received_at)
    _mask_rows(s, s.scalars(standups), {"body": None}, mask)


def redact_episode(app, account: str, episode_id: int, phrases: list[str], reason: str) -> dict:
    """문구를 주면 이 메모에서 옮겨 간 글에서 모두 가린다. 안 주면 메모만 통째로 가린다."""
    phrases = sorted({p for p in phrases if p}, key=len, reverse=True)  # 긴 것부터: 짧은 문구가 긴 문구를 쪼개지 않게

    def mask(t: str) -> str:
        for ph in phrases:
            t = t.replace(ph, MASK)
        return t

    with app.db.tx() as s:
        e = s.scalar(select(Episode).where(Episode.id == episode_id, Episode.account == account))
        if e is None:
            raise KeyError(episode_id)
        pages = _derived_pages(s, account, episode_id) if phrases else []
    body = mask(e.body) if phrases else MASK
    e_texts = chunks.chunk_text(body)
    e_vecs = metering.embed(app, e_texts, "document", account, e.profile)
    plans = []
    for p in pages:
        new = {"title": mask(p.title), "summary": mask(p.summary)[:MAX_SUMMARY], "current": mask(p.current)[:MAX_CURRENT]}
        texts = (
            [] if p.status == "merged" else chunks.page_chunk_texts({"type": p.type, "slug": p.slug, **new})
        )  # 합쳐진 페이지는 색인에 없다
        plans.append((p, new, texts, metering.embed(app, texts, "document", account, p.profile) if texts else []))
    with app.db.tx() as s:
        s.execute(text("set local folio.redact = 'on'"))
        s.execute(update(Episode).where(Episode.id == episode_id).values(body=body, redacted_at=func.now(), redaction_reason=reason))
        chunks.insert_chunks(
            s,
            account=account,
            profile=e.profile,
            source_type="episode",
            source_id=episode_id,
            texts=e_texts,
            vectors=e_vecs,
            model=app.embedder.model,
            agent=e.agent,
            repo=e.repo,
            occurred_at=e.occurred_at,
        )
        for p, new, texts, vecs in plans:
            s.execute(update(Page).where(Page.id == p.id).values(**new))
            if texts:
                chunks.insert_chunks(
                    s,
                    account=account,
                    profile=p.profile,
                    source_type="page",
                    source_id=p.id,
                    texts=texts,
                    vectors=vecs,
                    model=app.embedder.model,
                    repo=p.repo,
                )
        if phrases:
            _mask_copies(s, e, [p.id for p in pages], mask)
        if phrases and e.session_id:
            for lid, line_text in s.execute(
                select(RawLine.id, RawLine.text).where(RawLine.account == account, RawLine.session_id == e.session_id)
            ).all():
                masked = mask(line_text)
                if masked != line_text:
                    s.execute(update(RawLine).where(RawLine.id == lid).values(text=masked, redacted_at=func.now(), redaction_reason=reason))
    return {"episode": episode_id, "pages": [p.id for p in pages]}


def purge_profile(app, account: str, profile: str) -> dict:
    """계정·프로필 통째 지우기. 덧붙이기만 가드를 folio.purge 로만 연다."""

    def gone(s, model) -> int:
        return s.execute(delete(model).where(model.account == account, model.profile == profile)).rowcount

    with app.db.tx() as s:
        s.execute(text("set local folio.purge = 'on'"))
        result = {"chunks": gone(s, Chunk), "pages": gone(s, Page), "episodes": gone(s, Episode), "lines": gone(s, RawLine)}
        gone(s, SessionExtract)
    return result
