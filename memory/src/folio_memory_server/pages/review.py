"""돌아보기: 가까운 페이지 몇 장을 함께 보고 겹치거나 어긋난 곳을 바로잡는다.

드림은 새 노트가 올 때 그 노트와 가까운 페이지만 본다. 그래서 이미 있는 페이지끼리 겹치는 것(각도만 다른 페이지,
작업 폴더 이름이 붙은 페이지)과 두 페이지가 같은 것을 다르게 말하는 것은 드림만으로는 고쳐지지 않는다.
돌아보기는 노트 없이 페이지만 본다: 고쳤거나 아직 한 번도 보지 않은 페이지 하나(씨앗)와 그와 가까운 페이지를 본문으로 주고,
모델이 낸 고칠 줄 · 합치기 · 나누기 · 이름 바꾸기를 반영한다. 본문은 받지 않고 줄은 코드가 옮긴다 (page_edits.py).

- 본 페이지에는 본 때(`reviewed_at`)를 남긴다. 그 뒤로 바뀌지 않은 페이지는 씨앗이 되지 않는다.
- 하루에 `review_daily_runs`번까지만 돈다 (칸마다, 한 번에 모델 호출 한 번).
- 드림과 같은 실행 표(`memory_runs`)를 써서 같은 칸에서 드림과 함께 돌지 않는다. 읽지 않은 노트가 있으면 드림이 먼저다.
- 승인 없이 반영하는 일이라 `dream_auto_apply`가 꺼져 있으면 돌지 않는다."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from psycopg.errors import UniqueViolation
from sqlalchemy import SQLColumnExpression, and_, exists, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Card, Chunk, Episode, EpisodeMark, Page, PageHistory, Run
from folio_memory_server.ingest import chunks
from folio_memory_server.pages import cards as card_ops
from folio_memory_server.pages import page_edits
from folio_memory_server.pages.dream import MAX_CURRENT, Busy
from folio_memory_server.pages.schemas import OWNER_SLUGS
from folio_memory_server.providers.llm.schemas import PageRef, ReviewOutput
from folio_memory_server.shared import metering
from folio_memory_server.shared import queue as jobs
from folio_memory_server.shared.app import App

NEIGHBORS = 4  # 씨앗과 함께 본문으로 보여 주는 가까운 페이지 수
NEAR_CHUNKS = 24  # 가까운 페이지를 찾을 때 훑는 조각 수 (한 페이지가 조각 여러 개를 차지할 수 있다)
DAY = timedelta(days=1)

log = logging.getLogger(__name__)


def _due(account: str | SQLColumnExpression[str], profile: str | SQLColumnExpression[str | None]):
    """돌아볼 페이지의 조건: 한 번도 보지 않았거나, 본 뒤에 바뀌었다. 고정한 페이지와 합쳐진 페이지는 뺀다."""
    return and_(
        Page.account == account,
        Page.profile == profile,
        Page.status != "merged",
        ~Page.pinned,
        or_(Page.reviewed_at.is_(None), Page.updated_at > Page.reviewed_at),
    )


def _runs_today(account: str | SQLColumnExpression[str], profile: str | SQLColumnExpression[str | None]):
    return (
        select(func.count())
        .select_from(Run)
        .where(Run.account == account, Run.profile == profile, Run.kind == "review", Run.started_at > func.now() - DAY)
        .scalar_subquery()
    )


def enqueue_due(app: App) -> int:
    """돌아볼 페이지가 있고, 오늘 몫이 남았고, 읽지 않은 노트가 없는 칸에 돌아보기를 건다."""
    limit = app.settings.review_daily_runs
    if not limit or not app.settings.dream_auto_apply:
        return 0
    # 칸부터 추린다: 읽지 않은 노트와 오늘 몫을 페이지마다 다시 세지 않게
    due = select(Page.account, Page.profile).where(_due(Page.account, Page.profile), Page.profile.is_not(None)).distinct().subquery()
    unread = exists().where(
        Episode.account == due.c.account,
        Episode.profile == due.c.profile,
        Episode.kind != "legacy",
        ~exists().where(EpisodeMark.episode_id == Episode.id),
    )
    with app.db.tx() as s:
        rows = s.execute(select(due.c.account, due.c.profile).where(~unread, _runs_today(due.c.account, due.c.profile) < limit)).all()
        for account, profile in rows:
            jobs.enqueue(s, account, "review", {"profile": profile}, f"review:{account}:{profile}")
    return len(rows)


def run(app: App, account: str, profile: str, job_id: int | None = None) -> dict:
    """씨앗 하나와 그 이웃을 돌아본다. 같은 칸의 드림이나 돌아보기가 도는 중이면 Busy."""
    try:
        with app.db.tx() as s:
            run_id = s.scalars(insert(Run).values(account=account, profile=profile, kind="review").returning(Run.id)).one()
    except IntegrityError as e:
        if isinstance(e.orig, UniqueViolation):
            raise Busy(profile) from None
        raise
    try:
        result = _run(app, account, profile, run_id, job_id)
        with app.db.tx() as s:
            left = s.scalar(select(func.count()).select_from(Page).where(_due(account, profile)))
            room = s.scalars(select(_runs_today(account, profile))).one() < app.settings.review_daily_runs
            if left and room and result["pages_seen"]:  # 볼 페이지가 남았고 오늘 몫이 남았으면 바로 이어서
                jobs.enqueue(s, account, "review", {"profile": profile}, f"review:{account}:{profile}", after_success=True)
            s.execute(
                update(Run)
                .where(Run.id == run_id)
                .values(
                    status="done",
                    finished_at=func.now(),
                    pages_changed=result["pages_changed"],
                    cards_created=result["cards"],
                    summary=result.get("summary"),
                )
            )
    except Exception as e:
        with app.db.tx() as s:
            s.execute(update(Run).where(Run.id == run_id).values(status="failed", finished_at=func.now(), error=str(e)[:2000]))
        raise
    return {**result, "run_id": str(run_id), "pages_left": left}


def _run(app: App, account: str, profile: str, run_id: uuid.UUID, job_id: int | None) -> dict:
    with app.db.tx() as s:
        seed = s.scalar(
            select(Page)
            .where(_due(account, profile))
            # 본 뒤에 바뀐 페이지 먼저(지금 쓰이는 주제다), 그다음 한 번도 보지 않은 페이지. 그 안에서는 최근에 고친 것부터
            .order_by(Page.reviewed_at.is_(None), Page.updated_at.desc(), Page.id)
            .limit(1)
        )
        if seed is None:
            return {"pages_seen": 0, "pages_changed": 0, "cards": 0, "summary": "nothing to review"}
        pages = [_view(seed), *(_view(p) for p in _neighbors(s, seed))]
    today = datetime.now(UTC).date().isoformat()
    out, usage = app.llm.review(profile, pages, today)
    with app.db.tx() as s:
        metering.record_usage(s, usage, account, profile, job_id)
    seen = {(p["type"], p["slug"]): p for p in pages}
    changed = _fix(app, account, profile, run_id, job_id, out, seen)
    made = _move(app, account, profile, run_id, out, seen)
    with app.db.tx() as s:
        # 이번에 본 페이지와, 이 돌아보기가 고치거나 만든 페이지에 본 때를 남긴다. 그러지 않으면 방금 한 일 때문에 곧바로 다시 본다
        touched = or_(Page.id.in_([p["id"] for p in pages]), exists().where(PageHistory.page_id == Page.id, PageHistory.run_id == run_id))
        by_card = exists().where(PageHistory.page_id == Page.id, PageHistory.card_id == Card.id, Card.run_id == run_id)
        s.execute(
            update(Page).where(Page.account == account, Page.profile == profile, or_(touched, by_card)).values(reviewed_at=func.now())
        )
    applied = sum(1 for status in made if status == "applied")
    log.info("review %s: saw %d pages, fixed %d, cards %s", profile, len(pages), changed, made)
    return {"pages_seen": len(pages), "pages_changed": changed + applied, "cards": len(made), "summary": out.summary[:500]}


def _view(p: Page) -> dict:
    keys = ("id", "type", "slug", "title", "summary", "current", "version", "repo")
    return {k: getattr(p, k) for k in keys}


def _neighbors(s: Session, seed: Page) -> list[Page]:
    """씨앗과 가장 가까운 페이지들 (씨앗의 첫 조각과 다른 페이지 조각의 거리). 고정한 페이지는 고칠 수 없으니 뺀다."""
    mine = s.scalar(
        select(Chunk.embedding).where(Chunk.source_type == "page", Chunk.source_id == seed.id).order_by(Chunk.chunk_index).limit(1)
    )
    if mine is None:
        return []
    near = s.scalars(
        select(Chunk.source_id)
        .join(Page, Page.id == Chunk.source_id)
        .where(
            Chunk.source_type == "page",
            Chunk.account == seed.account,
            Chunk.profile == seed.profile,
            Chunk.source_id != seed.id,
            Page.status != "merged",
            ~Page.pinned,
        )
        .order_by(Chunk.embedding.cosine_distance(mine))
        .limit(NEAR_CHUNKS)
    ).all()
    ids = list(dict.fromkeys(near))[:NEIGHBORS]
    found = {p.id: p for p in s.scalars(select(Page).where(Page.id.in_(ids)))}
    return [found[i] for i in ids if i in found]


def _fix(app: App, account: str, profile: str, run_id: uuid.UUID, job_id: int | None, out: ReviewOutput, seen: dict) -> int:
    """고칠 줄을 반영한다 (페이지마다 한 번). 새 사실을 더하는 일은 돌아보기가 하지 않는다. 반영한 뒤의 본문과 버전을 seen에 적는다."""
    plans = []
    for fix in out.fixes:
        page = seen.get((fix.page.type, fix.page.slug))
        if page is None or any(p is page for p, *_ in plans) or any(e.op == "add" for e in fix.edits):
            continue
        try:
            body = page_edits.apply(page["current"], fix.edits)
        except page_edits.EditError as e:
            log.info("review fix on %s/%s dropped: %s", fix.page.type, fix.page.slug, e)
            continue
        if body != page["current"] and page_edits.has_facts(body):
            plans.append((page, body, fix.change, chunks.page_chunk_texts({**page, "current": body})))
    vecs = metering.embed(app, [t for *_, ts in plans for t in ts], "document", account, profile, job_id)
    changed = k = 0
    with app.db.tx() as s:
        for page, body, change, texts in plans:
            v = vecs[k : k + len(texts)]
            k += len(texts)
            cur = s.scalar(select(Page).where(Page.id == page["id"]).with_for_update())
            if cur is None or cur.version != page["version"] or cur.status == "merged" or cur.pinned:
                continue  # 그사이 누가 고쳤다 → 다음 돌아보기에서
            previous, cur.current = cur.current, body
            cur.version += 1
            cur.updated_at = func.now()
            s.flush()
            s.execute(
                insert(PageHistory).values(
                    page_id=cur.id, version=cur.version, change=change[:2000] or "review", previous_current=previous, run_id=run_id
                )
            )
            chunks.insert_chunks(
                s,
                account=account,
                profile=profile,
                source_type="page",
                source_id=cur.id,
                texts=texts,
                vectors=v,
                model=app.embedder.model,
                repo=cur.repo,
            )
            page["current"], page["version"] = body, cur.version
            changed += 1
    return changed


def _move(app: App, account: str, profile: str, run_id: uuid.UUID, out: ReviewOutput, seen: dict) -> list[str]:
    """합치기 · 나누기 · 이름 바꾸기를 카드로 남기고 바로 반영한다. 한 페이지는 한 번만 옮긴다. 카드마다의 결과를 돌려준다."""
    used: set[tuple[str, str]] = set()
    made: list[tuple[str, str, str, dict, int]] = []  # kind, title, reason, payload, base_version

    def take(*refs: PageRef) -> list[dict] | None:
        keys = [(r.type, r.slug) for r in refs]
        if len(set(keys)) != len(keys) or any(k in used or k not in seen for k in keys):
            return None
        used.update(keys)
        return [seen[k] for k in keys]

    for m in out.merges:
        if m.source.type != m.target.type or (m.source.type == "entity" and m.source.slug in OWNER_SLUGS):
            continue
        got = take(m.source, m.target)
        if got is None:
            continue
        source, target = got
        merged = page_edits.merge(target["current"], source["current"], source["title"])
        if len(merged) > MAX_CURRENT:
            log.info("review merge %s → %s dropped: %d chars", source["slug"], target["slug"], len(merged))
            continue
        payload = {
            "source": m.source.model_dump(),
            "target": m.target.model_dump(),
            "merged_current": merged,
            "target_version": target["version"],
        }
        made.append(
            ("page_merge", f"{source['type']}/{source['slug']} → {target['type']}/{target['slug']}", m.reason, payload, source["version"])
        )
    for sp in out.splits:
        got = take(sp.page)
        if got is None:
            continue
        (page,) = got
        try:
            left, bodies = page_edits.split(page["current"], [(p.sections, p.lines) for p in sp.new_pages])
        except page_edits.EditError as e:
            log.info("review split of %s dropped: %s", page["slug"], e)
            continue
        news = [
            {**p.model_dump(include={"type", "slug", "title", "summary"}), "current": b} for p, b in zip(sp.new_pages, bodies, strict=True)
        ]
        payload = {"page": sp.page.model_dump(), "new_pages": news, "hub_current": left if page_edits.has_facts(left) else None}
        made.append(("page_split", f"{page['type']}/{page['slug']} 나누기", sp.reason, payload, page["version"]))
    for r in out.renames:
        got = take(r.page)
        if got is None or (r.page.type == "entity" and r.page.slug in OWNER_SLUGS):
            continue
        (page,) = got
        payload = {"page": r.page.model_dump(), "new_type": r.new_type, "new_slug": r.new_slug, "title": r.title}
        made.append(("page_edit", f"{page['type']}/{page['slug']} 이름 바꾸기", r.reason, payload, page["version"]))

    results: list[str] = []
    for kind, title, reason, payload, base in made:
        with app.db.tx() as s:
            cid = s.scalars(
                insert(Card)
                .values(
                    account=account,
                    profile=profile,
                    run_id=run_id,
                    kind=kind,
                    title=title[:300],
                    reason=reason[:2000],
                    payload=payload,
                    base_version=base,
                )
                .returning(Card.id)
            ).one()
        try:
            results.append(card_ops.decide(app, account, str(cid), True)["status"])
        except (card_ops.CardError, IntegrityError) as e:  # 모양이 틀렸거나 이름이 겹친다: 다시 해도 같으니 닫는다
            log.warning("review card %s failed: %s", cid, e)
            with app.db.tx() as s:
                card_ops.mark(s, cid, "invalid")
            results.append("invalid")
    return results
