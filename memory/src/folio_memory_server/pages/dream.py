"""드림: 표시 없는 노트 + held 노트 → 페이지 고치기 (지우지 않고 버전으로).

모델은 페이지 본문을 `FULL_PAGES`장까지만 본다. 본문을 보여 주지 않은 페이지는 고치지 않는다:
가까운 페이지를 본문으로 다 보여 줄 수 있는 만큼만 새 노트를 읽고, 요약만 보여 준 페이지에 대한 쓰기·"이미 있음"·카드는 받지 않는다.
그런 답이 나온 노트는 그 페이지를 본문으로 보여 주며 같은 실행에서 한 번 더 묻고, 그래도 반영하지 못하면 보류한다.

카드(합치기·나누기·이름 바꾸기·공용 승격)도 드림이 끝나면 바로 반영한다 (`dream_auto_apply`).
에이전트 칸 브리프 카드(`brief_edit`)는 서로 다른 노트 5개 이상(`BRIEF_MIN_EVIDENCE`)을 근거로 댄 것만 만든다.
공용 칸은 '나 프로필'이라 카드가 아니라 `profile_ops`로 고친다: 모델은 할 일만 내고, 받을지는 코드가 정한다 (profile_lines.py).
고정(pinned) 페이지는 드림도 카드도 건드리지 않는다.

보류(held)한 노트는 까닭과 횟수를 남긴다. 다음 드림이면 풀리는 까닭(`SOON`)은 다음 드림이, 나머지는 하루 뒤에 다시 읽고,
`HELD_LIMIT`번 보류되면 닫아서 더는 모델에 보내지 않는다 (검색에는 계속 나온다. 사람이 `dream --held`로 다시 읽힌다)."""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Collection, Iterable
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from psycopg.errors import UniqueViolation
from pydantic import ValidationError
from sqlalchemy import and_, exists, func, insert, lateral, literal, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from folio_memory_server.db.models import Card, Chunk, Episode, EpisodeMark, Page, PageHistory, Run
from folio_memory_server.ingest import chunks
from folio_memory_server.pages import briefs as brief_ops
from folio_memory_server.pages import cards as card_ops
from folio_memory_server.pages import marks, page_edits, profile_lines, profile_store
from folio_memory_server.pages.marks import HELD_LIMIT, HELD_WAIT, PINNED, SOON, WHY_HELD, Hold, mark
from folio_memory_server.pages.schemas import OWNER_SLUGS, SHARED
from folio_memory_server.providers.base import OutputTruncated
from folio_memory_server.providers.llm.schemas import (
    BRIEF_MIN_EVIDENCE,
    CARD_PAYLOADS,
    CardProposal,
    DreamOutput,
    MergeProposal,
    PageWrite,
    SplitProposal,
    card_pages,
    card_payload,
)
from folio_memory_server.shared import metering
from folio_memory_server.shared import queue as jobs
from folio_memory_server.shared.app import App

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
MAX_CURRENT = 6000
MAX_EPISODES = 150
FULL_PAGES = 15  # 모델 호출 한 번에 본문까지 보여 주는 페이지 수 (나머지는 제목과 요약만)
NEAR_CHUNKS = 3  # 노트마다 가까운 페이지로 치는 페이지 조각 수
EVIDENCE_PER_PAGE = 20  # 브리프 근거로 고를 수 있게 페이지마다 보여 주는 최근 노트 id 수
BRIEF_PROFILE = profile_store.PROFILE  # 브리프를 고칠 수 있는 유일한 프로필: 다른 칸의 노트가 섞이지 않게

PageKey = tuple[str, str]  # (type, slug)

log = logging.getLogger(__name__)


def _marked(*outcomes: str):
    return exists().where(EpisodeMark.episode_id == Episode.id, EpisodeMark.outcome.in_(outcomes))


def _scope(account: str, profile: str):
    """드림이 읽는 기억. 다른 곳에서 옮겨 온 기억(legacy)은 빼 둔다: 한꺼번에 쌓여 있어 읽기 시작하면 AI 비용이 크게 든다."""
    return [Episode.account == account, Episode.profile == profile, Episode.kind != "legacy"]


def enqueue_due(app: App) -> int:
    """읽을 노트가 있는 칸에 드림을 건다: 때가 된 새 노트, 또는 다시 읽을 때가 된 보류 노트.

    닫힌 보류(`HELD_LIMIT`번)는 세지 않는다. 드림이 읽지 않을 노트로 드림을 걸면 같은 드림이 끝없이 다시 걸린다."""
    M = EpisodeMark
    unread = ~exists().where(M.episode_id == Episode.id)
    arrived = or_(
        and_(Episode.kind == "event", Episode.received_at < func.now() - timedelta(seconds=app.settings.dream_delay_seconds)),
        Episode.received_at < func.now() - timedelta(seconds=app.settings.notes_to_dream_seconds),
    )
    # 옮겨 온 기억은 정리하지 않는다 (_scope)
    mine = select(Episode.account, Episode.profile).where(Episode.kind != "legacy")
    # 매분 도는 문장이다. 두 까닭을 OR 로 묶으면 노트마다 두 조건을 따로 견주므로, 표시가 없는 노트와 보류 표시를 따로 찾아 합친다
    waited = mine.join(M, M.episode_id == Episode.id).where(M.outcome == "held", M.tries < HELD_LIMIT, M.marked_at < func.now() - HELD_WAIT)
    with app.db.tx() as s:
        rows = s.execute(mine.where(unread, arrived).union(waited)).all()
        for account, profile in rows:
            jobs.enqueue(s, account, "dream", {"profile": profile}, f"dream:{account}:{profile}")
    return len(rows)


class Busy(Exception):
    """같은 (계정, 프로필) 드림이 이미 도는 중."""


def run(app: App, account: str, profile: str, job_id: int | None = None, reread_held: bool = False) -> dict:
    """reread_held: 보류한 노트를 때를 기다리지 않고, 닫힌 것까지 모두 다시 읽는다 (사람이 시킬 때)."""
    try:
        with app.db.tx() as s:
            run_id = s.scalars(insert(Run).values(account=account, profile=profile).returning(Run.id)).one()
    except IntegrityError as e:
        if isinstance(e.orig, UniqueViolation):
            raise Busy(profile) from None
        raise
    try:
        result = _run(app, account, profile, run_id, job_id, reread_held)
        # 실행이 running인 동안 반영한다 → 같은 프로필 드림이 겹쳐 같은 카드를 두 번 반영하지 않는다
        result["auto_applied"] = apply_pending(app, account, profile) if app.settings.dream_auto_apply else {}
        with app.db.tx() as s:
            # 바로 이어서 할 노트: 한 번도 안 읽은 노트, 그리고 이 드림이 쓴 것과 카드가 반영되어 이제 풀릴 보류 (marks.SOON).
            # 확신이 없어 보류한 노트로는 잇지 않는다. 풀릴 보류도 HELD_LIMIT번이면 닫히므로 끝없이 이어지지 않는다.
            unread = s.scalar(
                select(func.count())
                .select_from(Episode)
                .where(
                    *_scope(account, profile),
                    or_(
                        ~exists().where(EpisodeMark.episode_id == Episode.id),
                        exists().where(EpisodeMark.episode_id == Episode.id, marks.soon()),
                    ),
                )
            )
            if unread:
                jobs.enqueue(
                    s,
                    account,
                    "dream",
                    {"profile": profile},
                    f"dream:{account}:{profile}",
                    after_success=True,
                )
            s.execute(
                update(Run)
                .where(Run.id == run_id)
                .values(
                    status="done",
                    finished_at=func.now(),
                    notes_read=result["notes_read"],
                    pages_changed=result["pages_changed"],
                    cards_created=result["cards"],
                    summary=result.get("summary"),
                )
            )
    except Exception as e:
        with app.db.tx() as s:
            s.execute(update(Run).where(Run.id == run_id).values(status="failed", finished_at=func.now(), error=str(e)[:2000]))
        raise
    return {**result, "run_id": str(run_id)}


def apply_pending(app: App, account: str, profile: str) -> dict:
    """이 프로필의 대기 카드를 오래된 것부터 반영한다 (승인 없이). 이미 쌓여 있는 공용 칸 카드는 사람이 정하게 둔다.

    모양이 틀린 카드는 invalid, 그사이 페이지가 바뀐 카드는 stale로 닫는다.
    임베딩 실패 같은 일시 오류는 pending으로 두고 다음 드림에서 다시 한다."""
    with app.db.tx() as s:
        ids = s.scalars(
            select(Card.id)
            .where(Card.account == account, Card.profile == profile, Card.status == "pending", brief_ops.agent_scope_filter())
            .order_by(Card.created_at)
        ).all()
    out: dict[str, int] = {}
    for cid in ids:
        try:
            status = card_ops.decide(app, account, str(cid), True)["status"]
        except (card_ops.CardError, IntegrityError) as e:  # 모양 틀림·고정·이름 겹침: 다시 해도 같으니 닫는다
            log.warning("auto-apply card %s failed: %s", cid, e)
            with app.db.tx() as s:
                closed = card_ops.mark(s, cid, "invalid")
            status = "invalid" if closed else "skipped"  # 그사이 사람이 결정한 카드는 그대로
        except Exception:
            log.exception("auto-apply card %s errored; left pending", cid)
            status = "error"
        out[status] = out.get(status, 0) + 1
    return out


def _to_read(account: str, profile: str, reread_held: bool):
    """이번에 읽을 노트: 안 읽은 노트 먼저, 그다음 다시 읽을 때가 된 보류 노트를 오래 안 읽은 것부터.

    보류가 많아도 새 노트가 밀리지 않고, 보류가 `MAX_EPISODES`개를 넘어도 실행마다 다음 것들이 차례로 읽힌다."""
    held = aliased(EpisodeMark)
    due = or_(held.reason.in_(SOON), held.marked_at < func.now() - HELD_WAIT)
    again = literal(True) if reread_held else and_(held.tries < HELD_LIMIT, due)
    was_held = held.episode_id.is_not(None)
    return (
        select(*Episode.__table__.c, was_held.label("was_held"), held.tries.label("held_tries"), held.reason.label("held_reason"))
        .outerjoin(held, and_(held.episode_id == Episode.id, held.outcome == "held"))
        .where(*_scope(account, profile), ~_marked("used", "kept"), or_(~was_held, again))
        .order_by(was_held, held.marked_at, Episode.id)
        .limit(MAX_EPISODES)
    )


def _run(app: App, account: str, profile: str, run_id: uuid.UUID, job_id: int | None, reread_held: bool = False) -> dict:
    with app.db.tx() as s:
        episodes = [dict(r) for r in s.execute(_to_read(account, profile, reread_held)).mappings()]
        if not episodes:
            return {"notes_read": 0, "pages_changed": 0, "cards": 0, "profile_changed": False, "summary": "nothing to do"}
        for e in episodes:  # 지난번에 왜 보류했는지를 모델에 알려 준다 (providers/llm/prompting.py)
            e["held_why"] = WHY_HELD.get(e["held_reason"])
        pages = [
            dict(r)
            for r in s.execute(
                select(
                    Page.id, Page.type, Page.slug, Page.title, Page.summary, Page.current, Page.version, Page.repo, Page.status, Page.pinned
                )
                .where(Page.account == account, Page.profile == profile, Page.status != "merged")
                # 목록의 줄이 바뀐 지 오래된 것부터: 본문만 고친 페이지는 제자리라 요청 글의 앞부분이 호출마다 같다 (캐시가 읽는다)
                .order_by(Page.listed_at, Page.id)
            ).mappings()
        ]
        candidates = [e["id"] for e in episodes]
        # 페이지가 많아 본문을 다 보여 줄 수 없을 때만 노트마다 가까운 페이지를 알아본다
        near = _near_pages(s, account, profile, candidates) if len(pages) > FULL_PAGES else {}
    held_before = {e["id"]: e["held_tries"] for e in episodes if e["was_held"]}
    if len(pages) > FULL_PAGES:
        episodes, full = _pick(episodes, near, held_before)
    else:
        full = {p["id"] for p in pages}
    page_list = [{**p, "full": p["id"] in full} for p in pages]
    briefs, brief_versions = _briefs(app, account) if profile == BRIEF_PROFILE else (None, {})
    if briefs is not None:
        evidence = _page_evidence(app, [p["id"] for p in page_list if p["full"]])
        page_list = [{**p, "evidence": evidence.get(p["id"], [])} for p in page_list]
    my_lines = None  # 나 프로필의 줄. None이면 이 드림은 프로필을 고칠 수 없다
    if profile == BRIEF_PROFILE and app.settings.dream_auto_apply:
        with app.db.tx() as s:
            my_lines = profile_store.editable(s, account)
    shown_lines = None if my_lines is None else profile_lines.shown(my_lines)
    today = datetime.now(UTC).date().isoformat()
    out, episodes = _ask(app, account, profile, job_id, episodes, page_list, today, briefs, shown_lines)

    ep_ids = {e["id"] for e in episodes}
    seen_page = {(p["type"], p["slug"]): p for p in pages}
    shown = {(p["type"], p["slug"]) for p in page_list if p["full"]}
    writes, known, kept, held, unseen, on_pinned = _assign(out, ep_ids, profile, seen_page, shown)
    if unseen:  # 요약만 본 페이지에 대한 답이 있었다 → 그 페이지를 본문으로 보여 주며 이 실행에서 한 번만 더 묻는다
        taken = {(w.type, w.slug) for w, _, _ in writes}
        again = _ask_again(app, account, profile, job_id, episodes, seen_page, today, unseen, taken)
        writes, known, kept = writes + again.writes, known + again.known, kept + again.kept
        on_pinned |= again.on_pinned
        settled = {i for _, used, _ in again.writes for i in used} | {i for i, _ in again.known} | set(again.kept)
        for i in set(unseen) - settled:  # 다시 물어도 반영하지 못한 노트는 보류
            held[i] = again.held.get(i) or Hold("unseen", seen_page[unseen[i]]["id"])
        log.info(
            "dream %s: %d notes pointed at pages shown as summary only, %d settled when asked again", profile, len(unseen), len(settled)
        )

    pinned = {k for k, p in seen_page.items() if p["pinned"]}
    written = {(w.type, w.slug) for w, _, _ in writes}
    hidden = set(seen_page) - shown  # 이미 있는데 첫 호출에서 요약만 보여 준 페이지
    cards = []
    for c in out.cards:
        if c.kind == "brief_edit" and profile != BRIEF_PROFILE:
            continue
        shape = CARD_PAYLOADS.get(c.kind)
        try:
            payload = shape.model_validate(_card_content(c, seen_page)).model_dump() if shape else None
        except ValidationError as e:
            log.warning("dream card %s dropped: bad payload (%s)", c.kind, e.error_count())
            payload = None
        except page_edits.EditError as e:
            log.warning("dream card %s dropped: %s", c.kind, e)
            payload = None
        # 공용으로 합치면 본인 페이지가 새어 나갈 수 있어 드림이 못 낸다
        if payload is None or payload.get("target_profile", "same") != "same":
            continue
        touched = {(t, slug) for t, slug, _ in card_pages(c.kind, payload)}
        # 고정 페이지, 이번 드림이 쓰는 페이지(카드가 쓰기 전 본문으로 덮어쓰지 않게), 본문을 못 본 페이지는 건드리지 않는다
        if touched & (pinned | written | hidden):
            continue
        base = None
        pg = payload.get("page") or payload.get("source")
        if pg and (pg["type"], pg["slug"]) in seen_page:
            base = seen_page[(pg["type"], pg["slug"])]["version"]
        tg = payload.get("target")
        if tg and (tg["type"], tg["slug"]) in seen_page:
            payload["target_version"] = seen_page[(tg["type"], tg["slug"])]["version"]
        if c.kind == "promote_shared" and pg and pg.get("slug") in OWNER_SLUGS:
            continue
        if c.kind == "brief_edit":
            if payload["scope"] == SHARED:  # 공용 칸은 profile_ops로만 고친다
                continue
            ids = _real_evidence(app, account, payload["evidence_episode_ids"])
            if len(ids) < BRIEF_MIN_EVIDENCE:  # 되풀이 근거가 모자란 브리프 카드는 버린다
                log.info("dream brief card dropped: %d/%d evidence notes", len(ids), BRIEF_MIN_EVIDENCE)
                continue
            if payload["scope"] not in brief_versions:  # 최근 받아 간 에이전트의 칸이 아니다
                continue
            payload["evidence_episode_ids"] = ids
            base = brief_versions[payload["scope"]]  # 승인 전 사람이 브리프를 고치면 stale
        cards.append((c.kind, c.title, c.reason, payload, base))

    # 지시문은 페이지가 넘칠 때 쓰지 말고 나누기 카드를 내고 노트를 보류하라고 한다. 그 노트는 확신이 없는 것이 아니라 나누기를 기다린다.
    splitting = [
        seen_page[key]["id"]
        for kind, _, _, p, _ in cards
        if kind == "page_split" and (key := (p["page"]["type"], p["page"]["slug"])) in seen_page
    ]
    if splitting:
        held.update({i: Hold("waits_split", splitting[0]) for i, why in held.items() if why.reason == "unsure"})

    # 1) 임베딩 먼저 (실패하면 아무것도 쓰지 않고 작업 재시도)
    plans = []
    for w, ids, body in writes:
        page = {"type": w.type, "slug": w.slug, "title": w.title[:200], "summary": w.summary[:200], "current": body}
        plans.append((w, ids, page, chunks.page_chunk_texts(page)))
    flat = [t for *_, ts in plans for t in ts]
    vecs = metering.embed(app, flat, "document", account, profile, job_id)

    # 2) 한 트랜잭션
    changed = 0
    with app.db.tx() as s:
        k = 0
        for w, ids, page, texts in plans:
            v = vecs[k : k + len(texts)]
            k += len(texts)
            cur = s.scalar(
                select(Page)
                .where(Page.account == account, Page.profile == profile, Page.type == w.type, Page.slug == w.slug)
                .with_for_update()
            )
            seen = seen_page.get((w.type, w.slug))
            # 그사이 합쳐졌거나 누가 고침 → 다음 드림에서 다시
            if cur is not None and (cur.status == "merged" or not seen or seen["version"] != cur.version):
                held.update(dict.fromkeys(ids, Hold("page_changed", cur.id)))
                continue
            if cur is not None:
                prev = cur.current
                cur.title, cur.summary, cur.current = page["title"], page["summary"], page["current"]
                cur.repo = w.repo or cur.repo
                cur.version += 1
                cur.updated_at = func.now()
                version, page_id, repo = cur.version, cur.id, cur.repo
                s.flush()
            else:
                version, prev, repo = 1, None, w.repo
                page_id = s.scalars(
                    insert(Page)
                    .values(
                        account=account,
                        profile=profile,
                        type=w.type,
                        slug=w.slug,
                        repo=w.repo,
                        title=page["title"],
                        summary=page["summary"],
                        current=page["current"],
                    )
                    .returning(Page.id)
                ).one()
            s.execute(
                insert(PageHistory).values(
                    page_id=page_id, version=version, change=w.change[:2000] or "update", previous_current=prev, run_id=run_id
                )
            )
            chunks.insert_chunks(
                s,
                account=account,
                profile=profile,
                source_type="page",
                source_id=page_id,
                texts=texts,
                vectors=v,
                model=app.embedder.model,
                repo=repo,
            )
            for eid in ids:
                mark(s, eid, "used", page_id, version, run_id)
            changed += 1
        for eid, p in known:
            mark(s, eid, "used", p["id"], p["version"], run_id)
        for eid in kept:
            page_id = on_pinned.get(eid)
            mark(s, eid, "kept", None, None, run_id, reason=PINNED if page_id else None, about_page_id=page_id)
        for eid, why in held.items():
            if eid not in held_before:
                mark(s, eid, "held", None, None, run_id, reason=why.reason, about_page_id=why.page_id)
            else:
                s.execute(
                    update(EpisodeMark)
                    .where(EpisodeMark.episode_id == eid, EpisodeMark.outcome == "held")
                    .values(marked_at=func.now(), run_id=run_id, tries=EpisodeMark.tries + 1, reason=why.reason, about_page_id=why.page_id)
                )
        for kind, title, reason, payload, base in cards:
            s.execute(
                insert(Card).values(
                    account=account,
                    profile=profile,
                    run_id=run_id,
                    kind=kind,
                    title=title[:300],
                    reason=reason[:2000],
                    payload=payload,
                    base_version=base,
                )
            )
        # 노트 표시와 한 트랜잭션이라, 실패하면 노트가 새 노트로 남아 다음 드림이 다시 센다
        profile_changed = shown_lines is not None and profile_store.dream_edit(
            s,
            account,
            run_id,
            out.profile_ops,
            read={e["id"]: e["body"] for e in episodes},
            fresh=ep_ids - set(held_before),
            shown={x["id"]: x["body"] for x in shown_lines},
        )
    return {
        "notes_read": len(episodes),
        "pages_changed": changed,
        "cards": len(cards),
        "profile_changed": profile_changed,
        "used": len(ep_ids) - len(kept) - len(held),
        "kept": len(kept),
        "held": len(held),
        # 이번 보류로 닫힌 노트: 더는 모델에 보내지 않는다
        "closed": sum(1 for eid in held if held_before.get(eid, 0) + 1 >= HELD_LIMIT),
        "summary": out.summary[:500],
    }


def _near_pages(s: Session, account: str, profile: str, episode_ids: list[int]) -> dict[int, set[int]]:
    """노트마다 가까운 페이지 id: 노트 첫 조각과 가장 가까운 페이지 조각 NEAR_CHUNKS개가 속한 페이지."""
    ec = Chunk.__table__.alias("ec")
    pc = Chunk.__table__.alias("pc")
    nearest = lateral(
        select(pc.c.source_id.label("page_id"))
        .where(pc.c.account == account, pc.c.profile == profile, pc.c.source_type == "page")
        .order_by(pc.c.embedding.cosine_distance(ec.c.embedding))
        .limit(NEAR_CHUNKS)
    )
    rows = s.execute(
        select(ec.c.source_id, nearest.c.page_id)
        .select_from(ec)
        .join(nearest, literal(True))
        .where(ec.c.source_type == "episode", ec.c.source_id.in_(episode_ids), ec.c.chunk_index == 0)
    ).all()
    near: dict[int, set[int]] = {}
    for episode_id, page_id in rows:
        near.setdefault(episode_id, set()).add(page_id)
    return near


def _pick(episodes: list[dict], near: dict[int, set[int]], held: Collection[int]) -> tuple[list[dict], set[int]]:
    """이번에 읽을 노트와 본문으로 보여 줄 페이지 id를 고른다 (페이지가 FULL_PAGES장을 넘을 때).

    읽는 순서대로, 가까운 페이지를 모두 본문으로 보여 줄 수 있는 동안만 노트를 넣는다. 첫 노트는 늘 들어간다.
    넘친 새 노트부터는 읽지 않는다. 표시가 없어 run()이 바로 이어 걸고, 그때는 그 노트가 앞에 서서 자리를 얻는다.
    보류 노트는 넘쳐도 빼지 않는다. 표시가 이미 있어 이어 걸리지 않는데, 다시 읽지 않아 하루 지난 표시가 남으면
    예약(enqueue_due)이 드림을 끝없이 다시 건다. 그래서 다 읽되 그 노트의 가까운 페이지는 자리가 남을 때만
    본문으로 보여 준다 (요약만 본 페이지에 대한 답은 _assign이 걸러 낸다)."""
    picked: list[dict] = []
    full: set[int] = set()
    for e in episodes:
        pages = near.get(e["id"], set())
        if not picked or len(full | pages) <= FULL_PAGES:
            full |= pages
        elif e["id"] not in held:
            break
        picked.append(e)
    return picked, full


def _ask(
    app: App,
    account: str,
    profile: str,
    job_id: int | None,
    episodes: list[dict],
    page_list: list[dict],
    today: str,
    briefs: dict[str, str] | None,
    my_lines: list[dict] | None,
) -> tuple[DreamOutput, list[dict]]:
    """모델을 부르고 쓴 양을 적는다. 답과 함께, 실제로 읽힌 노트를 돌려준다.

    답이 출력 한도에서 잘리면 노트를 반으로 줄여 다시 부른다. 노트 하나로도 잘리면 OutputTruncated.
    첫 호출에서 뺀 노트는 표시가 없어 다음 드림이 읽는다."""
    while True:
        try:
            out, usage = app.llm.dream(profile, episodes, page_list, today, briefs=briefs, profile_lines=my_lines)
        except OutputTruncated as e:
            with app.db.tx() as s:
                metering.record_usage(s, e.usage, account, profile, job_id)
            if len(episodes) == 1:
                raise
            episodes = episodes[: len(episodes) // 2]
            continue
        with app.db.tx() as s:
            metering.record_usage(s, usage, account, profile, job_id)
        return out, episodes


class Planned(NamedTuple):
    """받기로 한 쓰기 하나."""

    write: PageWrite
    notes: list[int]  # 근거 노트
    body: str  # 고친 뒤의 전체 본문 (새 페이지는 모델이 쓴 본문, 있는 페이지는 고칠 곳을 반영한 본문)


class _Assigned(NamedTuple):
    """모델의 답 하나에서 노트마다 정한 갈 곳. 노트 번호는 이 가운데 한 곳에만 있다."""

    writes: list[Planned]
    known: list[tuple[int, dict]]  # 이미 있는 사실: (노트, 그 사실이 있는 페이지)
    kept: list[int]
    held: dict[int, Hold]
    unseen: dict[int, PageKey]  # 요약만 본 페이지에 대한 답이라 받지 않은 노트 → 그 페이지
    on_pinned: dict[int, int]  # kept 가운데 고정한 페이지의 노트 → 그 페이지 id


def _assign(
    out: DreamOutput, ep_ids: set[int], profile: str, seen_page: dict[PageKey, dict], shown: set[PageKey], taken: Collection[PageKey] = ()
) -> _Assigned:
    """모델의 답에서 노트마다 갈 곳을 하나씩 정한다.

    shown: 이 호출에서 본문을 보여 준 페이지. 이미 있는 페이지인데 여기 없으면 모델은 제목과 요약만 본 것이다.
    그 페이지에 대한 쓰기(쓴 본문이 기존 본문을 통째로 대신한다)와 "이미 있음"(노트가 기본 검색에서 숨는다)은 받지 않는다.
    taken: 이 실행이 앞선 답으로 이미 쓰기로 한 페이지. 한 실행에서 한 페이지는 한 번만 쓰므로 또 쓰려는 노트는 보류한다."""
    assigned: set[int] = set()
    writes: list[Planned] = []
    known: list[tuple[int, dict]] = []
    on_pinned: dict[int, int] = {}
    held: dict[int, Hold] = {}
    unseen: dict[int, PageKey] = {}

    def hold(ids: Iterable[int], reason: str, page: dict | None = None):
        held.update(dict.fromkeys(ids, Hold(reason, page["id"] if page else None)))

    def claim(ids: Iterable[int]):
        ok = [i for i in ids if i in ep_ids and i not in assigned]
        assigned.update(ok)
        return ok

    for w in out.writes:
        ids = [i for i in w.episode_ids if i in ep_ids and i not in assigned]
        if not ids:
            continue
        key = (w.type, w.slug)
        page = seen_page.get(key)
        bad = (not SLUG_RE.match(w.slug)) or (w.type == "entity" and w.slug in OWNER_SLUGS and profile != "personal")
        if bad or key in taken:
            hold(claim(ids), "bad_name" if bad else "page_taken", page)
            continue
        if page and page["pinned"]:  # 고정 페이지는 고치지 않는다. 노트는 일회성처럼 남겨 검색에는 나오고, 고정을 풀면 다시 읽힌다
            for i in claim(ids):
                on_pinned[i] = page["id"]
            continue
        if page and key not in shown:
            unseen.update(dict.fromkeys(claim(ids), key))
            continue
        try:
            body = _body_after(w, page)
        except page_edits.EditError as e:
            log.info("dream write to %s/%s dropped: %s", w.type, w.slug, e)
            hold(claim(ids), "bad_edit", page)
            continue
        if page and body == page["current"]:  # 더하려던 줄이 이미 있다 → 고칠 것이 없으니 이미 있는 사실이다
            known.extend((i, page) for i in claim(ids))
            continue
        if len(body) > MAX_CURRENT:  # 다음 드림에서 page_split 카드로 다시 (지시문)
            hold(claim(ids), "page_full", page)
            continue
        writes.append(Planned(w, claim(ids), body))
    for k in out.already_known:
        key = (k.type, k.slug)
        if key not in seen_page:
            continue
        if key not in shown:
            unseen.update(dict.fromkeys(claim([k.episode_id]), key))
        elif claim([k.episode_id]):
            known.append((k.episode_id, seen_page[key]))
    for k in out.need_body:  # 본문을 보여 달라는 노트. 이미 보여 준 페이지나 없는 페이지를 가리켰으면 받지 않는다 (갈 곳이 없으니 보류된다)
        key = (k.type, k.slug)
        if key in seen_page and key not in shown:
            unseen.update(dict.fromkeys(claim([k.episode_id]), key))
    kept = claim(out.kept) + list(on_pinned)
    hold(claim(out.held), "unsure")
    hold(ep_ids - assigned, "missed")  # 모델이 빠뜨린 노트는 보류
    return _Assigned(writes, known, kept, held, unseen, on_pinned)


def _card_content(c: CardProposal, seen_page: dict[PageKey, dict]) -> dict:
    """모델이 낸 카드를 저장하는 모양으로 바꾼다. 합치기와 나누기는 모델이 본문을 적지 않고, 여기서 줄을 옮겨 본문을 만든다.

    모델이 옮겨 적다가 줄을 빠뜨릴 일이 없고, 6,000자짜리 본문을 다시 받는 출력도 들지 않는다.
    모르는 페이지를 가리키면 본문 없이 돌려주어 모양 검사에서 버려진다 (본문을 못 본 페이지를 건드리는 카드는 부르는 쪽이 버린다)."""
    raw = card_payload(c)
    if c.kind == "page_merge":
        if raw.get("target_profile", "same") != "same":  # 공용으로 합치는 카드는 서버(공용 승격)만 만든다
            return raw
        m = MergeProposal.model_validate(raw)
        source, target = seen_page.get((m.source.type, m.source.slug)), seen_page.get((m.target.type, m.target.slug))
        out: dict = {"source": m.source.model_dump(), "target": m.target.model_dump()}
        if source and target and source is not target:
            out["merged_current"] = page_edits.merge(target["current"], source["current"], source["title"])
        return out
    if c.kind == "page_split":
        sp = SplitProposal.model_validate(raw)
        page = seen_page.get((sp.page.type, sp.page.slug))
        if page is None:
            return {"page": sp.page.model_dump(), "new_pages": []}
        left, bodies = page_edits.split(page["current"], [(p.sections, p.lines) for p in sp.new_pages])
        news = [
            {**p.model_dump(include={"type", "slug", "title", "summary"}), "current": b} for p, b in zip(sp.new_pages, bodies, strict=True)
        ]
        # 남은 줄이 없으면 원래 페이지는 첫 새 페이지로 합쳐진다
        return {"page": sp.page.model_dump(), "new_pages": news, "hub_current": left if page_edits.has_facts(left) else None}
    return raw


def _body_after(w: PageWrite, page: dict | None) -> str:
    """이 쓰기를 반영한 뒤의 본문. 새 페이지는 모델이 쓴 본문, 있는 페이지는 고칠 곳만 반영한 본문이다.

    있는 페이지의 본문을 통째로 다시 써 온 답은 받지 않는다. 받으면 모델이 옮겨 적지 않은 줄이 조용히 사라진다."""
    if page is None:
        body = (w.current or "").strip("\n")
        if not body.strip():
            raise page_edits.EditError("새 페이지에 본문이 없다")
        return body
    if not w.edits:
        raise page_edits.EditError("있는 페이지인데 고칠 곳(edits)이 없다")
    return page_edits.apply(page["current"], w.edits)


def _ask_again(
    app: App,
    account: str,
    profile: str,
    job_id: int | None,
    episodes: list[dict],
    seen_page: dict[PageKey, dict],
    today: str,
    unseen: dict[int, PageKey],
    taken: set[PageKey],
) -> _Assigned:
    """요약만 본 페이지에 대해 답한 노트만 가지고, 그 페이지를 본문으로 보여 주며 한 번 더 묻는다.

    이때도 본문은 FULL_PAGES장까지만 보여 준다 (넘친 노트는 묻지 않는다). 브리프와 프로필 줄은 주지 않고 이 답의 카드와 profile_ops는 받지 않는다.
    여기서 받지 못한 노트(묻지 않은 노트, 또 요약만 본 페이지나 이미 쓰기로 한 페이지를 건드린 노트)는 부르는 쪽이 보류한다."""
    notes: list[dict] = []
    targets: set[PageKey] = set()
    for e in episodes:
        key = unseen.get(e["id"])
        if key is None or (key not in targets and len(targets) == FULL_PAGES):
            continue
        targets.add(key)
        notes.append(e)
    page_list = [{**p, "full": key in targets} for key, p in seen_page.items()]
    try:
        out, notes = _ask(app, account, profile, job_id, notes, page_list, today, None, None)
    except OutputTruncated:  # 노트 하나로도 잘린다. 첫 답까지 버리지 않게 이 노트들만 보류로 돌린다
        log.warning("dream %s: second ask cut at the output limit; %d notes held", profile, len(notes))
        return _Assigned([], [], [], {}, {}, {})
    return _assign(out, {e["id"] for e in notes}, profile, seen_page, targets, taken)


def _briefs(app: App, account: str) -> tuple[dict[str, str], dict[str, int]]:
    """칸마다 지금 본문과 판 번호: 공용 + 최근 브리프를 받아 간 에이전트 칸 (없는 칸은 빈 본문, 0판)."""
    with app.db.tx() as s:
        have = brief_ops.latest(s, account)
        names = [SHARED, *brief_ops.readers(s, account)]
    bodies = {n: have[n].body if n in have else "" for n in names}
    versions = {n: have[n].version if n in have else 0 for n in names}
    return bodies, versions


def _page_evidence(app: App, page_ids: list[int]) -> dict[int, list[int]]:
    """페이지마다 그 페이지에 쓰인 최근 노트 id (브리프 근거로 고를 수 있게)."""
    if not page_ids:
        return {}
    with app.db.tx() as s:
        rows = s.execute(
            select(EpisodeMark.page_id, EpisodeMark.episode_id)
            .where(EpisodeMark.page_id.in_(page_ids), EpisodeMark.outcome == "used")
            .order_by(EpisodeMark.episode_id.desc())
        ).all()
    out: dict[int, list[int]] = {}
    for pid, eid in rows:
        assert pid is not None  # 위의 in_ 조건이 빈 값을 거른다
        ids = out.setdefault(pid, [])
        if len(ids) < EVIDENCE_PER_PAGE and eid not in ids:
            ids.append(eid)
    return out


def _real_evidence(app: App, account: str, ids: list[int]) -> list[int]:
    """에이전트 칸 카드의 근거 중 실제로 있는 이 계정 personal 노트만 (지어낸 id와 자동 지시는 세지 않는다)."""
    want = sorted(set(ids))
    if not want:
        return []
    with app.db.tx() as s:
        return list(
            s.scalars(
                select(Episode.id)
                .where(
                    Episode.id.in_(want),
                    Episode.account == account,
                    Episode.profile == BRIEF_PROFILE,
                    Episode.origin.is_distinct_from("automation"),
                )
                .order_by(Episode.id)
            ).all()
        )
