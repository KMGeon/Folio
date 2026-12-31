from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from folio_server.auth.deps import require_admin
from folio_server.auth.principal import Principal
from folio_server.memory_gateway.service import MemoryUnavailable
from folio_server.usage import service
from folio_server.usage.schemas import AgentsUsage, Usage

router = APIRouter()


@router.get("/api/usage", response_model=Usage)
async def usage(
    request: Request,
    response: Response,
    days: int = Query(30, ge=1, le=366),
    p: Principal = Depends(require_admin),
) -> Usage:
    """memory `GET /api/memory/usage` as it is: AI calls per day, provider, model and purpose, and what they cost."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return await service.read_usage(request.app.state.memory, p, days)
    except MemoryUnavailable as e:
        raise HTTPException(e.status, e.detail) from None


@router.get("/api/usage/agents", response_model=AgentsUsage)
async def usage_agents(
    request: Request,
    response: Response,
    days: int = Query(30, ge=1, le=366),
    p: Principal = Depends(require_admin),
) -> AgentsUsage:
    """How each agent uses the memory: searches, saves, conversations and letters by day."""
    response.headers["Cache-Control"] = "no-store"
    state = request.app.state
    try:
        return await service.read_agents(state.memory, state.db, state.inbox_store, p, days)
    except MemoryUnavailable as e:
        raise HTTPException(e.status, e.detail) from None
