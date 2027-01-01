"""검색: 벡터(HNSW) + 글자조각(pg_bigm) 후보(candidates.py) → RRF → repo 가점·kept 감점 → 리랭커."""

from __future__ import annotations

import logging
import math
import re
import time
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import BigInteger, ColumnElement, RowMapping, SQLColumnExpression, and_, any_, exists, func, literal, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY, distinct_on
from sqlalchemy.orm import Session

from folio_memory_server.ai import status as ai_status
from folio_memory_server.db.models import EMBED_DIM, Chunk, Episode, EpisodeMark, Page
from folio_memory_server.providers.base import NotConfigured, Usage
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.search import candidates
from folio_memory_server.search.candidates import Placed, Source
from folio_memory_server.search.gate import passes, question_of, word_hits
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App

log = logging.getLogger(__name__)

RRF_K = 60
PIECES = 10  # 긴 노트 하나에서 재정렬 모델에 보이는 조각 수
RERANK_DOCS = 200  # 재정렬 모델에 한 번에 보이는 조각 수. 노트가 짧으면 노트 수(rerank_candidates)만큼만 간다
RELATED_CANDIDATES = 60
REPO_BOOST = 1.2
KEPT_PENALTY = 0.8
EVIDENCE_NOTES = 2  # 페이지 결과 하나에 근거로 붙이는 노트 수
EVIDENCE_CHARS = 300  # 근거 노트 하나의 글자 수
WORD = r"[\w.\-/]+"  # 질문에서 낱말 하나로 치는 것
# 낱말 후보는 질문의 벡터가 필요 없다: 바깥 모델이 벡터를 만드는 동안(수백 ms) 함께 찾는다. 한 검색이 DB 연결을 둘 쥐는 때는 없다
_WORDS = ThreadPoolExecutor(max_workers=8, thread_name_prefix="words")


def _terms(query: str) -> list[str]:
    seen, out = set(), []
    for w in re.findall(WORD, query.lower()):
        if len(w) >= 2 and w not in seen:
            seen.add(w)
            out.append(w)
    return out[:8]


def _visible(
    account: str,
    profiles: list[str],
    include_shared: bool,
    include_evidence: bool,
    types: list[str] | None,
    *,
    used_as_page: bool = False,
) -> list[ColumnElement[bool]]:
    """검색·관련 기억이 같이 쓰는 보이는 범위: 계정·profile(+공유), 페이지에 들어간 노트 빼기, 페이지 종류.

    used_as_page: 페이지에 들어간 노트(used)도 후보로 찾는다. 결과에는 그 노트 대신 담은 페이지가 나온다 (_used_pages).
    """
    C, M = Chunk, EpisodeMark
    scope = C.profile.in_(profiles)
    if include_shared:
        scope = or_(scope, C.profile.is_(None))
    vis: list[ColumnElement[bool]] = [C.account == account, scope]
    used = and_(C.source_type == "episode", exists().where(M.episode_id == C.source_id, M.outcome == "used"))
    if not include_evidence and not used_as_page:
        vis.append(~used)
    if types:
        typed_page = and_(C.source_type == "page", exists().where(Page.id == C.source_id, Page.type.in_(types)))
        vis.append(or_(typed_page, used) if used_as_page else typed_page)
    return vis


def _one_of(column: SQLColumnExpression[Any], ids: Iterable[int]) -> ColumnElement[bool]:
    """column 이 ids 가운데 하나다. 번호들을 배열 값 하나로 넘긴다.

    번호마다 값 자리를 만드는 IN 은 목록 길이마다 문장의 글이 달라진다. 후보 조각 수백 개의 번호를 넘길 때는 그만큼 보내고 읽는 데 시간이 든다.
    """
    return column == any_(literal(list(ids), ARRAY(BigInteger)))


def _used_pages(s: Session, episode_ids: list[int]) -> dict[int, set[int]]:
    """노트 → 그 노트를 담은 페이지(합쳐진 페이지는 합친 쪽으로 따라간다)."""
    if not episode_ids:
        return {}
    M, P = EpisodeMark, Page
    chain = (
        select(M.episode_id, M.page_id)
        .where(_one_of(M.episode_id, episode_ids), M.outcome == "used", M.page_id.is_not(None))
        .cte("used_chain", recursive=True)
    )
    prev = chain.alias()
    chain = chain.union(select(prev.c.episode_id, P.merged_into).join(P, P.id == prev.c.page_id).where(P.merged_into.is_not(None)))
    rows = s.execute(select(chain.c.episode_id, chain.c.page_id).join(P, P.id == chain.c.page_id).where(P.merged_into.is_(None))).all()
    out: dict[int, set[int]] = {}
    for eid, pid in rows:
        out.setdefault(eid, set()).add(pid)
    return out


def _shown_pages(s: Session, pages: Iterable[int], page_vis: Sequence[ColumnElement[bool]]) -> set[int]:
    """그 가운데 보이는 페이지: 보이는 범위(profile·종류) 안에 조각이 있는 것."""
    want = sorted(set(pages))
    if not want:
        return set()
    C = Chunk
    return set(s.execute(select(C.source_id).where(*page_vis, C.source_type == "page", _one_of(C.source_id, want)).distinct()).scalars())


def _sources(rows: Iterable[RowMapping], lift: dict[int, set[int]], shown: set[int]) -> dict[int, frozenset[Source]]:
    """조각 → 결과가 될 원본. 페이지에 들어간 노트는 그 노트를 담은 보이는 페이지들이고, 그런 페이지가 없으면 원본이 없다."""
    out: dict[int, frozenset[Source]] = {}
    for r in rows:
        if r["source_type"] == "episode" and r["source_id"] in lift:
            out[r["id"]] = frozenset(("page", p) for p in lift[r["source_id"]] if p in shown)
        else:
            out[r["id"]] = frozenset({(r["source_type"], r["source_id"])})
    return out


def _page_chunks(
    s: Session, pages: set[int], page_vis: Sequence[ColumnElement[bool]], qvec: list[float] | None, query: str
) -> dict[int, dict]:
    """페이지 → 그 페이지에서 질문에 가장 가까운 조각. 노트가 올려 준 페이지는 이 조각의 글로 결과에 나온다."""
    if not pages:
        return {}
    C = Chunk
    closest = C.embedding.cosine_distance(qvec) if qvec is not None else func.bigm_similarity(func.lower(C.text), func.lower(query)).desc()
    picks = s.execute(
        select(C.id)
        .where(*page_vis, C.source_type == "page", C.source_id.in_(pages))
        .order_by(C.source_id, closest)
        .ext(distinct_on(C.source_id))
    ).scalars()
    return {r["source_id"]: dict(r) for r in _details(s, list(picks))}


def _fused(lists: Iterable[tuple[float, list[Placed]]]) -> tuple[dict[int, float], dict[int, float]]:
    """조각 → (등수로 합친 값, 목록에서의 자리로 합친 값). 목록마다 가중치 / (RRF_K + 등수)를 더한다.

    한 원본의 조각들은 등수가 같아 첫째 값도 같다. 그 가운데 무엇이 질문에 더 잘 맞았는지는 둘째 값이 가린다.
    """
    rrf: dict[int, float] = {}
    spot: dict[int, float] = {}
    for weight, placed in lists:
        for p in placed:
            chunk = p.row["id"]
            rrf[chunk] = rrf.get(chunk, 0) + weight / (RRF_K + p.rank)
            spot[chunk] = spot.get(chunk, 0) + weight / (RRF_K + p.spot)
    return rrf, spot


def _worded(app: App, vis: Sequence[ColumnElement[bool]], terms: list[str], query: str) -> list[RowMapping]:
    with app.db.tx() as s:
        s.execute(text("set local plan_cache_mode = force_custom_plan"))  # 낱말마다 LIKE 선택도가 달라 일반 계획이 맞지 않는다
        # 조각이 수십만 개면 기본값(4MB)에 맞은 줄의 자리를 다 적지 못해, 쪽만 적어 두고 그 쪽의 글을 모두 다시 견준다. 다 적을 만큼 준다
        s.execute(text("set local work_mem = '16MB'"))
        return candidates.worded(s, vis, terms, query)


def _details(s: Session, ids: Iterable[int]):
    C, M = Chunk, EpisodeMark
    kept = exists().where(C.source_type == "episode", M.episode_id == C.source_id, M.outcome == "kept")
    return (
        s.execute(
            select(
                C.id,
                C.source_type,
                C.source_id,
                C.text,
                C.chunk_index,
                C.profile,
                C.repo,
                C.agent,
                Page.type.label("page_type"),
                Page.slug,
                Page.title,
                Page.updated_at,
                Page.version,
                Episode.kind.label("episode_kind"),
                func.coalesce(Episode.occurred_at, Episode.received_at).label("episode_at"),
                kept.label("kept"),
            )
            .outerjoin(Page, and_(C.source_type == "page", Page.id == C.source_id))
            .outerjoin(Episode, and_(C.source_type == "episode", Episode.id == C.source_id))
            .where(C.id.in_(list(ids)))
        )
        .mappings()
        .all()
    )


def _rerank_text(r: Mapping[Any, Any]) -> str:
    """리랭커에 줄 글: 페이지 조각에, 그 페이지를 찾게 한 노트 글을 덧붙인다."""
    return f"{r['text']}\n\n{r['note']}" if r.get("note") else r["text"]


def _to_rerank(ranked: list[dict], pieces: dict[Source, list[tuple[tuple, RowMapping]]], limit: int) -> list[tuple[int, dict]]:
    """재정렬 모델에 보일 (결과의 자리, 조각). 결과마다 대표 조각을 먼저 담고, 남는 자리에 긴 노트의 다음 조각을 앞선 결과부터 담는다."""
    docs = [(i, r) for i, r in enumerate(ranked[:limit])]
    for nth in range(1, PIECES):
        for i, r in enumerate(ranked[:limit]):
            more = sorted(pieces.get((r["source_type"], r["source_id"]), ()), key=lambda x: x[0], reverse=True)
            if nth < len(more):
                docs.append((i, {**r, **more[nth][1]}))
    return docs[:RERANK_DOCS]


def _joined(parts: list[dict]) -> str:
    """한 노트의 조각들을 원문 순서로 잇는다. 사이가 비면 줄임표를 넣는다."""
    parts = sorted(parts, key=lambda p: p["chunk_index"])
    out = parts[0]["text"]
    for prev, cur in zip(parts, parts[1:], strict=False):
        out += ("\n" if cur["chunk_index"] == prev["chunk_index"] + 1 else "\n…\n") + cur["text"]
    return out


def _evidence_notes(lifted: list[tuple[float, float, RowMapping]]) -> list[RowMapping]:
    """페이지 결과에 근거로 붙일 노트 조각: 그 페이지로 올라온 노트 가운데 질문에 가장 잘 맞은 것부터 EVIDENCE_NOTES개.

    페이지는 줄인 글이라 숫자·날짜 같은 세부값은 노트에만 남는다. 노트마다 가장 잘 맞은 조각 하나만 쓴다.
    한 페이지로 올라온 조각들은 점수가 같으므로(등수가 같다), 목록에서 앞선 조각을 더 잘 맞은 것으로 친다.
    """
    out: dict[int, RowMapping] = {}
    for _, _, n in sorted(lifted, key=lambda x: (-x[0], -x[1], x[2]["id"])):
        if n["source_id"] in out:
            continue
        out[n["source_id"]] = n
        if len(out) == EVIDENCE_NOTES:
            break
    return list(out.values())


def _evidence(n: RowMapping) -> dict:
    body, when = n["text"], n["episode_at"]
    return {
        "id": f"episode:{n['source_id']}",
        "text": body if len(body) <= EVIDENCE_CHARS else body[:EVIDENCE_CHARS] + "…",
        "date": when.isoformat() if when else None,
    }


def _closeness(vec_rows: list) -> dict[int, float]:
    """조각 → 질문과 뜻이 가까운 정도(1 - 코사인 거리). 길이가 0인 벡터는 거리가 숫자가 아니어서(NaN) 뺀다: 응답에 실을 수 없다."""
    return {r["id"]: 1 - float(r["d"]) for r in vec_rows if not math.isnan(r["d"])}


def _shape(r: Mapping[Any, Any], now: datetime, evidence: list[dict] | None = None, *, score_kind: str, similarity: float | None) -> dict:
    """응답에 싣는 결과 하나. score_kind부터 keyword_terms까지는 score가 무엇으로 만든 값인지와 주입 판정의 근거다.

    맞은 낱말 수(keyword_hits · keyword_terms)는 검색이 센 뒤에 채운다: 질문과 견줄 낱말이 없는 관련 기억에서는 0이다.
    """
    when = r["updated_at"] if r["source_type"] == "page" else r["episode_at"]
    return {
        "id": f"{r['source_type']}:{r['source_id']}",
        "source_type": r["source_type"],
        "source_id": r["source_id"],
        "text": r["text"],
        "page": f"{r['page_type']}/{r['slug']}" if r["source_type"] == "page" else None,
        "title": r["title"],
        "episode_kind": r["episode_kind"],
        "kept": r["kept"],
        "profile": r["profile"],
        "repo": r["repo"],
        "agent": r["agent"],
        "date": when.isoformat() if when else None,
        "age_days": (now - when).days if when else None,
        "score": round(min(r["score"], 1.0), 4),
        "score_kind": score_kind,
        "similarity": None if similarity is None else round(similarity, 4),
        "keyword_hits": 0,
        "keyword_terms": 0,
        "evidence": evidence or [],
    }


def _rerank(app: App, query: str, head: list[dict]) -> tuple[list[tuple[int, float]] | None, Usage | None]:
    """조각들을 재정렬한 순서. 실패하면 까닭을 남기고 None: 검색은 원래 순위로 답한다."""
    try:
        return app.reranker.rerank(query, [_rerank_text(h) for h in head], len(head))
    except ProviderError as e:
        log.warning("rerank skipped: %s", e)
        # 사람이 고쳐야 풀리는 거절만 회사 상태로 적는다. 시간 한도가 짧아(rerank_timeout) 가끔 늦는 것은 회사가 아픈 것이 아니다
        if e.reason in ("key_refused", "no_credit"):
            ai_status.note(app, e)
        return None, None


def search(
    app: App,
    *,
    account: str,
    profiles: list[str],
    include_shared: bool,
    query: str,
    top_k: int = 5,
    repo: str | None = None,
    types: list[str] | None = None,
    include_evidence: bool = False,
    rerank: bool = True,
    min_score: float = 0.0,
    gate: str = "auto",
    trace: bool = False,
) -> dict:
    """min_score가 0보다 크면 통과한 결과만 앞에서 top_k개 준다 (gate.passes).

    재정렬 모델이 답한 요청은 점수를 숫자로 견주고, 답하지 못한 요청은 순위 값이라 근거(뜻의 가까움·맞은 낱말)로 판정한다.
    """
    t0 = time.perf_counter()
    # 페이지에 들어간 노트도 찾되 결과에는 그 페이지를 올린다: 페이지는 요약이라 노트의 세부 낱말을 잃을 수 있다.
    lift_used = not include_evidence
    vis = _visible(account, profiles, include_shared, include_evidence, types, used_as_page=lift_used)
    terms = _terms(query)
    words = _WORDS.submit(_worded, app, vis, terms, query) if terms else None
    qvec = None
    try:
        qvec = metering.embed(app, [query], "query", account, profiles[0] if profiles else None)[0]
    except (NotConfigured, ProviderError) as e:  # 검색용 AI가 없거나 아프면 낱말로만 찾는다
        log.warning("vector search skipped: %s", e)
        ai_status.note(app, e)
    t_embed = time.perf_counter()
    kw_rows = words.result() if words else []  # 아래에서 연결을 잡기 전에 기다린다: 쥔 채 기다리면 연결이 모자랄 때 서로 막힌다
    with app.db.tx() as s:
        # 조건에 걸러져 줄이 모자라면 색인을 더 훑게 한다: 이것이 꺼져 있으면 ef_search개까지만 온다 (후보는 FETCH개를 가져온다)
        s.execute(text("set local hnsw.iterative_scan = relaxed_order"))
        # 넓게 훑어 다 읽은 것과 거의 같은 200개를 얻는다 (100이면 99.2%, 800이면 99.9%. 7ms쯤 더 든다)
        s.execute(text("set local hnsw.ef_search = 800"))
        s.execute(text("set local plan_cache_mode = force_custom_plan"))  # 칸의 크기마다 알맞은 계획이 다르다
        vec_rows = candidates.nearest(s, vis, qvec, app.embedder.model) if qvec is not None else []
        fetched = [*vec_rows, *kw_rows]
        # 등수를 매기기 전에 결과가 될 원본부터 정한다: 페이지에 들어간 노트는 그 노트를 담은 페이지의 자리로 센다.
        # 페이지 쪽 보이는 범위(profile·종류)를 그대로 건다
        page_vis = _visible(account, profiles, include_shared, False, types)
        lift = _used_pages(s, sorted({r["source_id"] for r in fetched if r["source_type"] == "episode"})) if lift_used else {}
        shown = _shown_pages(s, set().union(*lift.values()), page_vis)
        sources = _sources(fetched, lift, shown)
        vec_kept, kw_kept = candidates.place(vec_rows, sources), candidates.place(kw_rows, sources)
        rrf, spot = _fused([(1, vec_kept), (app.settings.keyword_weight, kw_kept)])
        details = list(_details(s, rrf))
        raised = {p for d in details if d["source_type"] == "episode" for p in lift.get(d["source_id"], ()) if p in shown}
        page_chunk = _page_chunks(s, raised, page_vis, qvec, query)
    t_db = time.perf_counter()
    norm = (1 + app.settings.keyword_weight) / (RRF_K + 1)
    best: dict[Source, dict] = {}
    # 페이지 → 그 페이지로 올라온 노트 조각과 넘겨준 점수, 목록에서의 자리
    lifted: dict[Source, list[tuple[float, float, RowMapping]]] = {}
    pieces: dict[Source, list[tuple[tuple, RowMapping]]] = {}  # 노트 → 후보에 든 그 노트의 조각들
    closeness = _closeness([p.row for p in vec_kept])
    nearest: dict[Source, float] = {}  # 결과 → 그 조각들(올라온 노트 조각 포함) 가운데 질문과 가장 가까운 정도
    for d in details:
        base = rrf[d["id"]] / norm
        to_page = d["source_type"] == "episode" and d["source_id"] in lift
        if to_page:
            # 페이지에 들어간 노트는 결과에서 빼고, 그 페이지가 노트의 점수를 받는다. 노트 글은 리랭커가 같이 보고, 결과에는 근거로 붙는다.
            targets = [({**page_chunk[p], "note": d["text"]}) for p in lift[d["source_id"]] if p in page_chunk]
        else:
            targets = [d]
        for t in targets:
            sc = base
            if repo and t["repo"] and t["repo"].lower() == repo.lower():
                sc *= REPO_BOOST
            if t["kept"]:
                sc *= KEPT_PENALTY
            key = (t["source_type"], t["source_id"])
            if to_page:
                lifted.setdefault(key, []).append((sc, spot[d["id"]], d))
            if d["id"] in closeness:
                nearest[key] = max(closeness[d["id"]], nearest.get(key, -1.0))
            # 한 원본의 조각들은 점수가 같다: 그 가운데 목록에서 앞선 조각을 보이고, 그것도 같으면 번호가 작은 조각을 보인다
            order = (sc, spot[d["id"]], -d["id"])
            if not to_page and d["source_type"] == "episode":
                pieces.setdefault(key, []).append((order, d))
            if key not in best or order > best[key]["order"]:
                best[key] = {**t, "score": sc, "order": order, "note": t.get("note") or best.get(key, {}).get("note")}
    ranked = sorted(best.values(), key=lambda r: r["score"], reverse=True)
    fused_order = [(r["source_type"], r["source_id"]) for r in ranked]
    reranked = False
    if rerank and ranked:
        n = app.settings.rerank_candidates
        docs = _to_rerank(ranked, pieces, n)
        tail = ranked[n:]
        order, usage = _rerank(app, query, [d for _, d in docs])
        if usage:
            with app.db.tx() as conn:
                metering.record_usage(conn, usage, account, profiles[0] if profiles else None)
        if order:
            scored = []
            for idx, rel in order:
                at, d = docs[idx]
                adj = (
                    rel
                    * (REPO_BOOST if repo and d["repo"] and d["repo"].lower() == repo.lower() else 1)
                    * (KEPT_PENALTY if d["kept"] else 1)
                )
                scored.append((at, {**d, "score": adj, "score_kind": "rerank"}))
            scored.sort(key=lambda x: x[1]["score"], reverse=True)
            # 조각을 관련도 순으로 top_k개까지 담는다. 한 노트의 조각들은 결과 하나로 묶는다: 긴 노트가 섞여도 받는 글의 양은 그대로다
            by_source: dict[int, list[dict]] = {}
            for at, d in scored[:top_k]:
                if at not in by_source or d["score"] >= min_score:
                    by_source.setdefault(at, []).append(d)
            answers = [{**parts[0], "text": _joined(parts)} for parts in by_source.values()]
            left = max(0, top_k - len(scored))
            low = scored[-1][1]["score"]
            ranked = answers + [{**t, "score": min(t["score"], low)} for t in tail[:left]]
            reranked = True
    now = datetime.now(UTC)
    asked = question_of(re.findall(WORD, query))
    # 재정렬 모델이 답한 요청은 뒤쪽 결과까지 숫자로만 거른다. 재정렬에 넘기지 않은 뒤쪽은 재정렬된 것의 가장 낮은 점수 아래로 눌려 있다:
    # 낱말이 맞았다고 뒤쪽을 넣으면, 재정렬 모델이 떨어뜨린 것보다 뒤에 있던 것이 들어간다.
    by_number = reranked or gate == "score"
    results: list[dict] = []
    for r in ranked:
        if len(results) >= top_k:
            break
        key = (r["source_type"], r["source_id"])
        notes = _evidence_notes(lifted.get(key, []))
        # 재정렬 모델이 점수를 준 것만 "rerank"다
        row = _shape(r, now, [_evidence(n) for n in notes], score_kind=r.get("score_kind", "rank"), similarity=nearest.get(key))
        # 숫자로 거르는 요청은 숫자부터 본다: 낱말은 응답에 실을 결과에서만 센다 (질문 낱말이 많으면 세는 데 시간이 든다)
        if by_number and not passes(row, min_score=min_score, gate="score"):
            continue
        # 낱말은 에이전트가 받는 글에서 찾는다: 결과의 조각 글과 근거 노트 조각의 글 (근거는 300자로 줄이기 전의 글)
        body = "\n".join([r["text"], *(n["text"] for n in notes)]).lower()
        row["keyword_hits"], row["keyword_terms"] = word_hits(asked.words, body), len(asked.words)
        named = any(core in body for core in asked.cores)
        if by_number or passes(row, min_score=min_score, gate=gate, min_similarity=app.settings.min_similarity, identifier_hit=named):
            results.append(row)
    t_end = time.perf_counter()
    out_trace = None
    if trace:

        def dedup(placed: list[Placed]):
            return list(dict.fromkeys((p.row["source_type"], p.row["source_id"]) for p in placed))

        out_trace = {
            "vector": dedup(vec_kept),
            "keyword": dedup(kw_kept),
            "fused": fused_order,
            "final": [(r["source_type"], r["source_id"]) for r in ranked],
        }
    return {
        "results": results,
        "reranked": reranked,
        "trace": out_trace,
        "timing_ms": {
            "embed": round((t_embed - t0) * 1000, 1),
            "db": round((t_db - t_embed) * 1000, 1),
            "total": round((t_end - t0) * 1000, 1),
        },
    }


def page_id(app: App, account: str, profile: str, include_shared: bool, type: str, slug: str) -> int | None:
    """type+slug로 가리킨 페이지. 자기 profile의 것이 공용보다 먼저다."""
    scope = Page.profile == profile
    if include_shared:
        scope = or_(scope, Page.profile.is_(None))
    with app.db.tx() as s:
        return s.scalar(
            select(Page.id)
            .where(Page.account == account, Page.type == type, Page.slug == slug, scope)
            .order_by(Page.profile.asc().nulls_last())
            .limit(1)
        )


def related(
    app: App,
    *,
    account: str,
    profiles: list[str],
    include_shared: bool,
    source_type: str,
    source_id: int,
    top_k: int = 5,
    include_evidence: bool = False,
) -> dict | None:
    """기억 하나(페이지·노트)와 뜻이 가까운 다른 기억. 기준 기억 조각들의 평균 벡터로 이웃을 찾는다.

    기준 기억이 보이는 범위 밖이거나 조각이 없으면 None. 바깥 모델을 부르지 않는다 (저장된 벡터만 쓴다).
    """
    C = Chunk
    base = _visible(account, profiles, include_shared, True, None)
    same = and_(C.source_type == source_type, C.source_id == source_id)
    with app.db.tx() as s:
        center = s.scalar(select(func.avg(C.embedding, type_=VECTOR(EMBED_DIM))).where(*base, same))
        if center is None:
            return None
        s.execute(text("set local hnsw.iterative_scan = relaxed_order"))
        s.execute(text("set local hnsw.ef_search = 100"))
        dist = C.embedding.cosine_distance(center)
        vis = _visible(account, profiles, include_shared, include_evidence, None)
        near = s.execute(select(C.id, dist.label("d")).where(*vis, ~same).order_by(dist).limit(RELATED_CANDIDATES)).mappings().all()
        sim = {r["id"]: 1 - float(r["d"]) for r in near}
        details = _details(s, sim) if sim else []
    best: dict[tuple[str, int], dict] = {}
    for d in details:
        key = (d["source_type"], d["source_id"])
        sc = max(sim[d["id"]], 0.0)
        if key not in best or sc > best[key]["score"]:
            best[key] = {**d, "score": sc}
    ranked = sorted(best.values(), key=lambda r: r["score"], reverse=True)
    now = datetime.now(UTC)
    return {"results": [_shape(r, now, score_kind="similarity", similarity=r["score"]) for r in ranked[:top_k]]}
