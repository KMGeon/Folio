"""가리기와 지우기. DB 가드는 folio.redact / folio.purge 안에서만 연다.

가리기는 노트 하나에서 시작해 그 글이 옮겨 적힌 곳을 끝까지 따라간다: 노트 → 페이지(합치기·나누기·공용 승격으로
이어진 페이지까지)와 그 이력 → 드림 실행 요약·카드 → 그 뒤에 쓰인 프로필 줄·브리프·스탠드업, 그리고 노트가 나온 대화 원문과
그 대화로 만든 한 일(worklog/).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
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
    ProfileEvidence,
    ProfileLine,
    RawLine,
    Recall,
    Run,
    SessionExtract,
    Standup,
    Worklog,
)
from folio_memory_server.db.pool import affected
from folio_memory_server.ingest import chunks
from folio_memory_server.pages import briefs, profile_lines, profile_store
from folio_memory_server.pages.schemas import BRIEF_LIMIT, SHARED
from folio_memory_server.providers.llm.schemas import MAX_CURRENT
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App
from folio_memory_server.shared.mask import MASK
from folio_memory_server.worklog import store as worklogs

MAX_SUMMARY = 200  # DB 한도. 짧은 문구를 가리면 글이 길어질 수 있어 본문·요약·브리프는 한도에서 자른다


def _derived_pages(s: Session, account: str, episode_id: int) -> list[Page]:
    """노트가 들어간 페이지와, 거기서 글이 옮겨 간 페이지 전부 (합쳐져 없어진 페이지도).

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


def _mask_rows(s: Session, rows: Iterable[Any], columns: dict[str, int | None], mask: Callable[[str], str]) -> None:
    """행마다 문구가 든 칸만 고친다. columns: 칸 이름 → 글자 수 한도 (없으면 None)."""
    for row in rows:
        for name, limit in columns.items():
            old = getattr(row, name)
            new = _mask_json(old, mask)
            if new != old:
                setattr(row, name, new[:limit] if limit and isinstance(new, str) else new)


def _mask_copies(s: Session, e: Episode, page_ids: list[int], mask: Callable[[str], str]) -> None:
    """페이지 이력과, 드림이 이 노트를 읽고 쓴 다른 글."""
    history = list(s.scalars(select(PageHistory).where(PageHistory.page_id.in_(page_ids))))
    _mask_rows(s, history, {"change": None, "previous_current": MAX_CURRENT}, mask)
    marked = s.scalars(select(EpisodeMark.run_id).where(EpisodeMark.episode_id == e.id, EpisodeMark.run_id.is_not(None)))
    run_ids = {*marked, *(h.run_id for h in history if h.run_id)}
    card_ids = {h.card_id for h in history if h.card_id}
    _mask_rows(s, s.scalars(select(Run).where(Run.id.in_(run_ids))), {"summary": None, "error": None}, mask)
    # 브리프와 스탠드업에는 어느 노트에서 왔는지가 다 남지 않는다. 노트가 들어온 뒤에 쓴 것을 모두 본다
    written = select(Brief).where(Brief.account == e.account, Brief.approved_at >= e.received_at)
    bodies = list(s.scalars(written))
    _mask_rows(s, bodies, {"body": BRIEF_LIMIT}, mask)
    card_ids |= {b.card_id for b in bodies if b.card_id}  # 브리프를 쓴 카드에도 같은 본문이 있다
    # 아직 반영하지 않은 카드는 모두 본다: 승인하면 가린 문구가 페이지로 되돌아온다
    cards = select(Card).where(Card.account == e.account, or_(Card.id.in_(card_ids), Card.run_id.in_(run_ids), Card.status == "pending"))
    _mask_rows(s, s.scalars(cards), {"title": None, "reason": None, "payload": None}, mask)
    standups = select(Standup).where(Standup.account == e.account, func.greatest(Standup.generated_at, Standup.edited_at) >= e.received_at)
    _mask_rows(s, s.scalars(standups), {"body": None}, mask)


def _mask_profile(s: Session, e: Episode, mask: Callable[[str], str] | None) -> None:
    """프로필 줄을 가리고, 지금 공용 본문을 남은 줄로 다시 만든다. 브리프(_mask_copies)와 같은 만큼 가려야 다시 만든 본문에 되살아나지 않는다.

    mask가 없으면(노트를 통째로 가림) 이 노트를 근거로 둔 줄을 통째로 가려 내리고, 그 줄이 실린 판과 카드에서도 가린다."""
    linked = ProfileLine.id.in_(select(ProfileEvidence.line_id).where(ProfileEvidence.episode_id == e.id))
    mine = select(ProfileLine).where(ProfileLine.account == e.account)
    if mask:
        # 이 노트가 근거인 줄, 노트 뒤에 만든 줄, 아직 올라올 수 있는 줄(대기 중인 카드처럼 때와 상관없이)
        may_return = ProfileLine.status.in_(("candidate", "demoted", "removed"))
        rows = list(s.scalars(mine.where(or_(linked, ProfileLine.created_at >= e.received_at, may_return))))
        # 그리고 노트 뒤에 쓴 공용 판에 실린 줄. 그 판은 _mask_copies가 이미 가렸다
        bodies = s.scalars(select(Brief.body).where(Brief.account == e.account, Brief.scope == SHARED, Brief.approved_at >= e.received_at))
        written = {ln for body in bodies for ln in body.split("\n")}
        rows += [r for r in s.scalars(mine) if f"- {mask(r.body)}" in written]
        _mask_rows(s, rows, {"body": BRIEF_LIMIT}, mask)
    else:
        rows = list(s.scalars(mine.where(linked)))
        if not rows:
            return
        gone = {f"- {r.body}" for r in rows}

        def hide(t: str) -> str:
            return "\n".join(f"- {MASK}" if ln in gone else ln for ln in t.split("\n"))

        since = min(r.created_at for r in rows)
        bodies = list(s.scalars(select(Brief).where(Brief.account == e.account, Brief.scope == SHARED, Brief.approved_at >= since)))
        _mask_rows(s, bodies, {"body": BRIEF_LIMIT}, hide)
        cards = select(Card).where(Card.id.in_([b.card_id for b in bodies if b.card_id]))
        _mask_rows(s, s.scalars(cards), {"payload": None}, hide)
        for r in rows:
            r.body = MASK
            if r.status != "replaced":
                r.status = "removed"
    s.flush()
    lines, now = profile_store.load(s, e.account), briefs.current(s, e.account, SHARED)
    if lines and now is not None:
        profile_lines.fit(lines)  # 짧은 문구를 가리면 글이 길어진다
        profile_store.save(s, e.account, lines)
        now.body = profile_lines.render(lines)


def redact_episode(app: App, account: str, episode_id: int, phrases: list[str], reason: str) -> dict:
    """문구를 주면 이 노트에서 옮겨 간 글에서 모두 가린다. 안 주면 노트와 이 노트를 근거로 둔 프로필 줄만 통째로 가리고,
    노트가 나온 대화의 한 일은 비운 뒤 그 노트의 근거 줄을 빼고 다시 만든다."""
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
        # 드림이나 사람이 같은 때에 가리기 전 글로 새 판을 쓰지 않게 칸을 모두 잠근다 (페이지 다음, 카드 앞)
        for scope in sorted({SHARED, *s.scalars(select(Brief.scope).where(Brief.account == account).distinct())}):
            briefs.lock(s, account, scope)
        now = {b: b.body for b in briefs.latest(s, account).values()}
        if phrases:
            _mask_copies(s, e, [p.id for p in pages], mask)
        _mask_profile(s, e, mask if phrases else None)
        for b, before in now.items():
            if b.body != before:  # 가리기 전에 열어 둔 글로 저장하면 stale이 되게 판 번호를 올린다 (새 판은 만들지 않는다)
                b.version += 1
        if phrases and e.session_id:
            for lid, line_text in s.execute(
                select(RawLine.id, RawLine.text).where(RawLine.account == account, RawLine.session_id == e.session_id)
            ).all():
                masked = mask(line_text)
                if masked != line_text:
                    s.execute(update(RawLine).where(RawLine.id == lid).values(text=masked, redacted_at=func.now(), redaction_reason=reason))
        # 한 일은 맨 끝에 (worklogs.lock은 마지막에 잡는다). 만드는 작업은 같은 잠금 안에서 원문과 조각이 그대로인지 보고 저장한다:
        # 가리기보다 먼저 저장한 것은 여기서 고치고, 나중에 저장하려는 것은 바뀐 것을 보고 처음부터 다시 만든다
        if phrases:
            worklogs.mask_text(s, account, e.session_id, e.received_at, phrases)
        elif e.session_id:
            for profile, day in sorted(worklogs.forget(s, account, e.session_id)):
                worklogs.enqueue(s, account, profile, "day", day, after_success=True, pull_earlier=True)  # 비운 화면을 사람이 기다린다
    return {"episode": episode_id, "pages": [p.id for p in pages]}


def purge_profile(app: App, account: str, profile: str) -> dict:
    """계정·프로필 통째 지우기. 덧붙이기만 가드를 folio.purge 로만 연다. personal이면 거기서 나온 나 프로필도 지운다."""

    def gone(s: Session, model: type[Chunk | Page | Episode | RawLine | SessionExtract | Recall | Worklog]) -> int:
        return affected(s.execute(delete(model).where(model.account == account, model.profile == profile)))

    with app.db.tx() as s:
        s.execute(text("set local folio.purge = 'on'"))
        result = {"chunks": gone(s, Chunk), "pages": gone(s, Page), "episodes": gone(s, Episode), "lines": gone(s, RawLine)}
        gone(s, SessionExtract)
        gone(s, Recall)
        if profile == profile_store.PROFILE:
            briefs.lock(s, account, SHARED)
            _purge_lines(s, account)
        worklogs.lock(s, account)  # 원문을 지운 뒤에: 만들던 쪽이 먼저 저장했으면 그 행까지 지우고, 나중이면 원문이 없어 저장하지 않는다
        gone(s, Worklog)
    return result


def _purge_lines(s: Session, account: str) -> None:
    """프로필 줄과, 첫 줄이 생긴 뒤에 쓴 공용 판·카드를 지운다. 그 전에 사람이 쓴 판은 남는다."""
    first = s.scalar(select(func.min(ProfileLine.created_at)).where(ProfileLine.account == account))
    if first is None:
        return
    since = [Brief.account == account, Brief.scope == SHARED, Brief.approved_at >= first]
    card_ids = [i for i in s.scalars(select(Brief.card_id).where(*since)) if i is not None]
    s.execute(delete(Brief).where(*since))
    s.execute(delete(Card).where(Card.id.in_(card_ids)))
    s.execute(delete(ProfileLine).where(ProfileLine.account == account))
