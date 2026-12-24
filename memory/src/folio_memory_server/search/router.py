"""검색 입구: POST /api/memory/recall, POST /api/memory/related."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select

from folio_memory.redaction import redact
from folio_memory_server.admin.auth import Principal
from folio_memory_server.db.models import Page
from folio_memory_server.search import service as searchmod
from folio_memory_server.search.schemas import RecallIn, RelatedIn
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
        query=redact(r.query),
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


def _related(p: Principal, r: RelatedIn):
    prof = resolve(p, r.profile, r.repo)
    if r.id:
        kind, num = r.id.split(":")
        source_type, source_id = kind, int(num)
    elif r.type and r.slug:
        scope = Page.profile == prof
        if p.reads_shared:
            scope = or_(scope, Page.profile.is_(None))
        with A().db.tx() as s:
            pid = s.scalar(
                select(Page.id)
                .where(Page.account == p.account, Page.type == r.type, Page.slug == r.slug, scope)
                .order_by(Page.profile.asc().nulls_last())
                .limit(1)
            )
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
