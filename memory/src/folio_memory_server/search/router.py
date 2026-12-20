"""검색 입구: POST /api/memory/recall."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from folio_memory_server.admin.auth import Principal
from folio_memory_server.search import service as searchmod
from folio_memory_server.search.schemas import RecallIn
from folio_memory_server.shared.deps import principal, resolve
from folio_memory_server.shared.state import A

router = APIRouter(prefix="/api/memory")


def _search(p: Principal, r: RecallIn):
    prof = resolve(p, r.profile, r.repo)
    out = searchmod.search(
        A(),
        account=p.account,
        profiles=[prof],
        include_shared=p.reads_shared,
        query=r.query,
        top_k=r.top_k,
        repo=r.repo,
        types=[r.type] if r.type else None,
        include_evidence=r.include_evidence,
        rerank=r.rerank,
    )
    out["results"] = [x for x in out["results"] if x["score"] >= r.min_score]
    out["profile"] = prof
    return out


@router.post("/recall")
def recall(r: RecallIn, p: Principal = Depends(principal)):
    return _search(p, r)
