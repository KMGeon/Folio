"""검색 입구: POST /api/memory/recall, POST /api/memory/related."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from folio_memory.redaction import redact
from folio_memory_server.search import recalls
from folio_memory_server.search import service as searchmod
from folio_memory_server.search.schemas import RecallIn, RelatedIn
from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import principal, resolve
from folio_memory_server.shared.state import A

router = APIRouter(prefix="/api/memory")


def _search(p: Principal, r: RecallIn):
    app, prof = A(), resolve(p, r.profile, r.repo)
    out = searchmod.search(
        app,
        account=p.account,
        profiles=[prof],
        include_shared=p.reads_shared,
        query=redact(r.query),
        top_k=r.top_k,
        repo=r.repo,
        types=[r.type] if r.type else None,
        include_evidence=r.include_evidence,
        rerank=r.rerank,
        min_score=r.min_score,
        gate=r.gate,
    )
    out["profile"] = prof
    agent, tool = p.tags(r.agent)
    # 저절로 찾는 플러그인만 주입 기준을 보낸다. 사람이나 에이전트가 직접 찾을 때는 기준이 없다
    auto, took = r.min_score > 0, out["timing_ms"]["total"]
    recalls.record(app, account=p.account, profile=prof, agent=agent, tool=tool, auto=auto, hits=len(out["results"]), took_ms=took)
    return out


@router.post("/recall")
def recall(r: RecallIn, p: Principal = Depends(principal)):
    return _search(p, r)


def _related(p: Principal, r: RelatedIn):
    prof = resolve(p, r.profile, r.repo)
    if r.id:
        kind, num = r.id.split(":")
        source_type, source_id = kind, int(num)
    elif r.type and r.slug:
        pid = searchmod.page_id(A(), p.account, prof, p.reads_shared, r.type, r.slug)
        if pid is None:
            raise HTTPException(404, "page not found")
        source_type, source_id = "page", pid
    else:
        raise HTTPException(422, "id 또는 type+slug 가 필요합니다")
    out = searchmod.related(
        A(),
        account=p.account,
        profiles=[prof],
        include_shared=p.reads_shared,
        source_type=source_type,
        source_id=source_id,
        top_k=r.top_k,
        include_evidence=r.include_evidence,
    )
    if out is None:
        raise HTTPException(404, "memory not found")
    return {**out, "source": f"{source_type}:{source_id}", "profile": prof}


@router.post("/related")
def related(r: RelatedIn, p: Principal = Depends(principal)):
    return _related(p, r)
