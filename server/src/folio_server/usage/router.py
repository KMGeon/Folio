from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from folio_server.auth.deps import require_admin
from folio_server.auth.principal import Principal
from folio_server.memory_gateway.service import MemoryUnavailable
from folio_server.usage.schemas import Usage
from folio_server.usage.service import read_usage

router = APIRouter()


@router.get("/api/usage", response_model=Usage)
async def usage(
    request: Request,
    response: Response,
    days: int = Query(30, ge=1, le=366),
    p: Principal = Depends(require_admin),
) -> Usage:
    """memory `GET /api/memory/usage` as it is: AI calls per day, provider, model and purpose."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return await read_usage(request.app.state.memory, p, days)
    except MemoryUnavailable as e:
        raise HTTPException(e.status, e.detail) from None
