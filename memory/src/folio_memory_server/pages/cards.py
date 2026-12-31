"""카드 반영: base_version이 다르면 stale. 드림이 끝나면 자동으로, 웹에서는 손으로도 부른다.

내용 모양이 틀렸거나 고정(pinned) 페이지를 건드리는 카드는 CardError."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Brief, Card, Chunk, Page, PageHistory, to_dict
from folio_memory_server.ingest import chunks
from folio_memory_server.pages import briefs, profile_store
from folio_memory_server.pages.schemas import OWNER_SLUGS, SHARED
from folio_memory_server.providers.llm.schemas import CARD_PAYLOADS, MAX_CURRENT, card_pages
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App

CardId = uuid.UUID | str  # 웹에서 온 번호는 글자다


class CardError(ValueError):
    pass


def _page(s: Session, account: str, profile: str | None, ref: Any, lock: bool = True) -> Page | None:
    t = ref["type"] if isinstance(ref, dict) else ref.type
    slug = ref["slug"] if isinstance(ref, dict) else ref.slug
    q = select(Page).where(Page.account == account, Page.profile.is_not_distinct_from(profile), Page.type == t, Page.slug == slug)
    return s.scalar(q.with_for_update() if lock else q)


def _texts(page: Page, current: str) -> list[str]:
    return chunks.page_chunk_texts({"type": page.type, "slug": page.slug, "title": page.title, "summary": page.summary, "current": current})


def _history(s: Session, page_id: int, version: int, change: str, previous: str | None, card_id: CardId) -> None:
    s.execute(insert(PageHistory).values(page_id=page_id, version=version, change=change, previous_current=previous, card_id=card_id))


def _write_page(
    app: App, s: Session, page: Page, *, current: str, change: str, card_id: CardId, texts: list[str], vecs: list[list[float]]
) -> int:
    previous = page.current
    page.current = current
    page.version += 1
    page.updated_at = func.now()
    s.flush()
    _history(s, page.id, page.version, change, previous, card_id)
    chunks.insert_chunks(
        s,
        account=page.account,
        profile=page.profile,
        source_type="page",
        source_id=page.id,
        texts=texts,
        vectors=vecs,
        model=app.embedder.model,
        repo=page.repo,
    )
    return page.version


def _merge_into(s: Session, src: Page, target_id: int, card_id: CardId, change: str) -> None:
    previous = src.current
    src.status, src.merged_into = "merged", target_id
    src.version += 1
    src.updated_at = func.now()
    s.flush()
    _history(s, src.id, src.version, change, previous, card_id)
    s.execute(delete(Chunk).where(Chunk.source_type == "page", Chunk.source_id == src.id))


def list_cards(app: App, account: str, status: str) -> list[dict]:
    """이 상태의 카드 (새것부터)."""
    with app.db.tx() as s:
        rows = s.scalars(select(Card).where(Card.account == account, Card.status == status).order_by(Card.created_at.desc()))
        return [to_dict(c) for c in rows]


def _set_status(s: Session, card_id: CardId, status: str) -> None:
    s.execute(update(Card).where(Card.id == card_id).values(status=status, decided_at=func.now()))


def mark(s: Session, card_id: CardId, status: str) -> bool:
    """아직 pending인 카드만 닫는다 (자동 반영에서 invalid). 닫았으면 True."""
    return (
        s.scalar(
            update(Card).where(Card.id == card_id, Card.status == "pending").values(status=status, decided_at=func.now()).returning(Card.id)
        )
        is not None
    )


def discard(s: Session, card_id: CardId) -> None:
    """받지 않은 직접 고치기의 카드를 지운다. 두면 승인을 기다리는 카드가 되거나, 그 글이 가리기가 닿지 않는 곳에 남는다."""
    s.execute(delete(Card).where(Card.id == card_id, Card.status != "applied"))


def _stale(s: Session, card_id: CardId) -> dict:
    _set_status(s, card_id, "stale")
    return {"status": "stale"}


def _moved(card: Card, page: Page) -> bool:
    """카드를 만든 뒤 페이지가 바뀌었나 (base_version 낙관적 잠금)."""
    return card.base_version is not None and page.version != card.base_version


def decide(app: App, account: str, card_id: str, approve: bool) -> dict:
    with app.db.tx() as s:
        card = s.scalar(select(Card).where(Card.id == card_id, Card.account == account).with_for_update())
        if card is None:
            raise CardError("card not found")
        if card.status != "pending":
            raise CardError(f"card is {card.status}")
        if not approve:
            _set_status(s, card_id, "rejected")
            return {"status": "rejected"}
        handler, shape = HANDLERS.get(card.kind), CARD_PAYLOADS.get(card.kind)
        if handler is None or shape is None:
            raise CardError(f"unknown card kind {card.kind}")
        try:
            payload = shape.model_validate(card.payload).model_dump()
        except ValidationError as e:
            raise CardError(f"bad {card.kind} payload: {e.error_count()} errors") from None
        for t, slug, shared in card_pages(card.kind, payload):
            pinned = s.scalar(
                select(Page.id).where(
                    Page.account == account,
                    Page.profile.is_not_distinct_from(None if shared else card.profile),
                    Page.type == t,
                    Page.slug == slug,
                    Page.pinned,
                )
            )
            if pinned is not None:
                raise CardError(f"page {t}/{slug} is pinned")
    return handler(app, account, card, payload)


def _brief_edit(app: App, account: str, card: Card, p: dict) -> dict:
    scope, body = p["scope"], p.get("body", "")
    with app.db.tx() as s:
        briefs.lock(s, account, scope)  # 승인 둘, 승인 + 직접 저장이 겹치면 뒤의 것은 stale
        last = briefs.current(s, account, scope)
        now = last.version if last else 0
        if card.base_version is not None and now != card.base_version:  # 카드를 만든 뒤 브리프가 바뀜 → 덮어쓰지 않는다
            _set_status(s, card.id, "stale")
            return {"status": "stale"}
        version = now + 1
        if scope == SHARED:
            try:
                body = profile_store.person_edit(s, account, body)
            except profile_store.TooLong as e:
                raise CardError(str(e)) from None
        s.execute(insert(Brief).values(account=account, scope=scope, body=body, version=version, card_id=card.id))
        _set_status(s, card.id, "applied")
    return {"status": "applied", "brief_version": version}


def _page_split(app: App, account: str, card: Card, p: dict) -> dict:
    news = p.get("new_pages") or []
    if not news:
        raise CardError("page_split needs new_pages")
    profile = card.profile
    prepared = []
    for n in news:
        pg = {
            "type": n["type"],
            "slug": n["slug"],
            "title": n.get("title") or n["slug"],
            "summary": (n.get("summary") or "")[:200],
            "current": n["current"],
        }
        ts = chunks.page_chunk_texts(pg)
        prepared.append((pg, ts, metering.embed(app, ts, "document", account, profile)))
    hub = p.get("hub_current")
    hub_texts: list[str] = []
    with app.db.tx() as s:
        src = _page(s, account, profile, p["page"], lock=False)
        if src is None or _moved(card, src):
            return _stale(s, card.id)
        if hub is not None:
            hub_texts = _texts(src, hub)
    hub_vecs = metering.embed(app, hub_texts, "document", account, profile)
    with app.db.tx() as s:
        src = _page(s, account, profile, p["page"])
        if src is None or _moved(card, src):
            return _stale(s, card.id)
        ids = []
        for pg, ts, vs in prepared:
            if _page(s, account, profile, pg, lock=False):
                raise CardError(f"page exists: {pg['type']}/{pg['slug']}")
            pid = s.scalars(
                insert(Page)
                .values(
                    account=account,
                    profile=profile,
                    type=pg["type"],
                    slug=pg["slug"],
                    repo=src.repo,
                    title=pg["title"],
                    summary=pg["summary"],
                    current=pg["current"],
                )
                .returning(Page.id)
            ).one()
            _history(s, pid, 1, f"split from {src.type}/{src.slug}", None, card.id)
            chunks.insert_chunks(
                s,
                account=account,
                profile=profile,
                source_type="page",
                source_id=pid,
                texts=ts,
                vectors=vs,
                model=app.embedder.model,
                repo=src.repo,
            )
            ids.append(pid)
        if hub is not None and hub_texts:
            _write_page(app, s, src, current=hub, change="split → hub", card_id=card.id, texts=hub_texts, vecs=hub_vecs)
        else:
            _merge_into(s, src, ids[0], card.id, "split → merged")
        _set_status(s, card.id, "applied")
    return {"status": "applied", "new_pages": ids}


def _page_merge(app: App, account: str, card: Card, p: dict) -> dict:
    profile = card.profile
    target_profile = profile if p.get("target_profile", "same") == "same" else None
    merged_current = p.get("merged_current")
    with app.db.tx() as s:
        tgt = _page(s, account, target_profile, p["target"], lock=False)
        if tgt is None:
            raise CardError("target page not found")
        texts = _texts(tgt, merged_current) if merged_current else []
    vecs = metering.embed(app, texts, "document", account, profile)
    with app.db.tx() as s:
        src = _page(s, account, profile, p["source"])
        tgt = s.scalar(select(Page).where(Page.id == tgt.id).with_for_update())
        if tgt is None:
            raise CardError("target page not found")
        if src is None or _moved(card, src) or src.status == "merged":
            return _stale(s, card.id)
        if p.get("target_version") is not None and tgt.version != p["target_version"]:
            return _stale(s, card.id)  # 카드를 만든 뒤 target이 바뀜 → 쓰기 전 본문으로 덮어쓰지 않는다
        if merged_current is not None and texts:
            _write_page(
                app, s, tgt, current=merged_current, change=f"merged {src.type}/{src.slug}", card_id=card.id, texts=texts, vecs=vecs
            )
        _merge_into(s, src, tgt.id, card.id, f"merged into {tgt.type}/{tgt.slug}")
        _set_status(s, card.id, "applied")
        return {"status": "applied", "target": tgt.id}


def _page_edit(app: App, account: str, card: Card, p: dict) -> dict:
    with app.db.tx() as s:
        src = _page(s, account, card.profile, p["page"])
        if src is None or _moved(card, src):
            return _stale(s, card.id)
        old = f"{src.type}/{src.slug}"
        src.type = p.get("new_type") or src.type
        src.slug = p.get("new_slug") or src.slug
        src.title = p.get("title") or src.title
        src.version += 1
        src.updated_at = func.now()
        s.flush()
        _history(s, src.id, src.version, f"renamed {old} → {src.type}/{src.slug}", src.current, card.id)
        _set_status(s, card.id, "applied")
    return {"status": "applied"}


def _promote_shared(app: App, account: str, card: Card, p: dict) -> dict:
    profile = card.profile
    with app.db.tx() as s:
        src = _page(s, account, profile, p["page"], lock=False)
        if src is None:
            raise CardError("page not found")
        if src.type == "entity" and src.slug in OWNER_SLUGS:
            raise CardError("entity/me cannot be shared")
        texts = chunks.page_chunk_texts(src)
    vecs = metering.embed(app, texts, "document", account, None)
    with app.db.tx() as s:
        src = _page(s, account, profile, p["page"])
        if src is None or _moved(card, src):
            return _stale(s, card.id)
        shared = _page(s, account, None, src, lock=False)
        if shared is not None:
            _set_status(s, card.id, "stale")
            merged = f"{shared.current}\n{src.current}"
            if len(merged) > MAX_CURRENT:
                return {"status": "stale"}
            s.execute(
                insert(Card).values(
                    account=account,
                    profile=profile,
                    kind="page_merge",
                    title=f"{src.type}/{src.slug} → 공용과 합치기",
                    reason="공용에 같은 페이지가 있어 승격 대신 합치기",
                    base_version=src.version,
                    payload={
                        "source": {"type": src.type, "slug": src.slug},
                        "target": {"type": src.type, "slug": src.slug},
                        "target_profile": "shared",
                        "merged_current": merged,
                    },
                )
            )
            return {"status": "stale", "replaced_by": "page_merge"}
        sid = s.scalars(
            insert(Page)
            .values(
                account=account,
                profile=None,
                type=src.type,
                slug=src.slug,
                repo=src.repo,
                title=src.title,
                summary=src.summary,
                current=src.current,
            )
            .returning(Page.id)
        ).one()
        _history(s, sid, 1, f"promoted from {profile}", None, card.id)
        chunks.insert_chunks(
            s,
            account=account,
            profile=None,
            source_type="page",
            source_id=sid,
            texts=texts,
            vectors=vecs,
            model=app.embedder.model,
            repo=src.repo,
        )
        _merge_into(s, src, sid, card.id, "promoted to shared")
        _set_status(s, card.id, "applied")
    return {"status": "applied", "shared_page": sid}


HANDLERS = {
    "brief_edit": _brief_edit,
    "page_split": _page_split,
    "page_merge": _page_merge,
    "page_edit": _page_edit,
    "promote_shared": _promote_shared,
}
