"""가리기 입구 (관리자). 지우기(purge)는 작업(job)으로만 돈다."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from folio_memory_server.privacy import service as redact
from folio_memory_server.privacy.schemas import RedactIn
from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import admin
from folio_memory_server.shared.state import A

router = APIRouter(prefix="/api/memory")


@router.post("/episodes/{episode_id}/redact")
def redact_ep(episode_id: int, r: RedactIn, p: Principal = Depends(admin)):
    try:
        return redact.redact_episode(A(), p.account, episode_id, r.phrases, r.reason)
    except KeyError:
        raise HTTPException(404, "episode not found") from None
