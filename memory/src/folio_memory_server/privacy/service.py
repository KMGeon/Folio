"""가리기와 지우기. DB 가드는 folio.redact / folio.purge 안에서만 연다."""

from __future__ import annotations

from sqlalchemy import delete, func, select, text, update

from folio_memory_server.admin import metering
from folio_memory_server.db.models import Chunk, Episode, EpisodeMark, Page, PageHistory, RawLine, SessionExtract
from folio_memory_server.ingest import chunks

MASK = "[가림]"


def redact_episode(app, account: str, episode_id: int, phrases: list[str], reason: str) -> dict:
    with app.db.tx() as s:
        e = s.scalar(select(Episode).where(Episode.id == episode_id, Episode.account == account))
        if e is None:
            raise KeyError(episode_id)
        pages = s.scalars(
            select(Page)
            .join(EpisodeMark, EpisodeMark.page_id == Page.id)
            .where(EpisodeMark.episode_id == episode_id, Page.status != "merged")
        ).all()

    def mask(t: str) -> str:
        for ph in phrases:
            if ph:
                t = t.replace(ph, MASK)
        return t

    body = mask(e.body) if phrases else MASK
    e_texts = chunks.chunk_text(body)
    e_vecs = metering.embed(app, e_texts, "document", account, e.profile)
    page_plans = []
    for p in pages:
        current = mask(p.current)
        ts = chunks.page_chunk_texts({"type": p.type, "slug": p.slug, "title": p.title, "summary": p.summary, "current": current})
        page_plans.append((p, current, ts, metering.embed(app, ts, "document", account, p.profile)))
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
        for p, current, ts, vs in page_plans:
            s.execute(update(Page).where(Page.id == p.id).values(current=current))
            for hid, prev in s.execute(
                select(PageHistory.id, PageHistory.previous_current).where(
                    PageHistory.page_id == p.id, PageHistory.previous_current.is_not(None)
                )
            ).all():
                s.execute(update(PageHistory).where(PageHistory.id == hid).values(previous_current=mask(prev)))
            chunks.insert_chunks(
                s,
                account=account,
                profile=p.profile,
                source_type="page",
                source_id=p.id,
                texts=ts,
                vectors=vs,
                model=app.embedder.model,
                repo=p.repo,
            )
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
