"""mem0 Platform routes under /mcp (DEPRECATED, see __init__.py). Tokens only, as mem0 sends them."""

from __future__ import annotations

import uuid
from collections.abc import Mapping

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from folio_server.auth.principal import Principal
from folio_server.auth.token_auth import AuthError, extract_token
from folio_server.auth.tokens import SCOPE_MEMORY
from folio_server.mem0_compat import repo, service
from folio_server.mem0_compat.schemas import AddIn, SearchIn
from folio_server.memory_gateway.service import MemoryUnavailable

PREFIX = "/mcp"
DEPRECATION = {"Deprecation": "true"}

router = APIRouter(prefix=PREFIX, include_in_schema=False)


def mem0_token(headers: Mapping[str, str]) -> str | None:
    """mem0's own scheme, `Authorization: Token <key>`, then folio's (Bearer, X-API-Key)."""
    lowered = {k.lower(): v for k, v in headers.items()}
    scheme, _, value = (lowered.get("authorization") or "").strip().partition(" ")
    if scheme.lower() == "token" and value.strip():
        return value.strip()
    return extract_token(headers)


async def mem0_principal(request: Request) -> Principal:
    try:
        p = await request.app.state.token_auth.authenticate(mem0_token(request.headers))
    except AuthError as e:
        # mem0's client reads `detail` from an error answer.
        raise HTTPException(status_code=e.status, detail=e.detail, headers=e.headers or None) from None
    if SCOPE_MEMORY not in p.scopes:
        raise HTTPException(status_code=403, detail="이 토큰에는 기억 권한이 없습니다")
    return p


def _refused(e: service.Mem0Refused) -> JSONResponse:
    return JSONResponse(e.body(), status_code=e.status, headers=DEPRECATION)


def _unreachable(e: MemoryUnavailable) -> JSONResponse:
    return _refused(service.Mem0Refused(e.status, e.detail))


@router.get("/v1/ping/")
async def ping(request: Request, response: Response, p: Principal = Depends(mem0_principal)) -> dict:
    await service.count(request.app.state.db, "ping", p)
    response.headers.update(DEPRECATION)
    # MemoryClient reads user_email, and org_id/project_id when both are set (folio has neither).
    return {"status": "ok", "message": "API key is valid", "user_email": p.email, "org_id": None, "project_id": None}


@router.post("/v3/memories/add/")
async def add(body: AddIn, request: Request, response: Response, p: Principal = Depends(mem0_principal)) -> Response:
    state = request.app.state
    await service.count(state.db, "add", p, body.agent_id)
    try:
        event = await service.add(state.memory, state.db, p, body, state.settings.mem0_compat_profiles)
    except service.Mem0Refused as e:
        return _refused(e)
    except MemoryUnavailable as e:
        return _unreachable(e)
    return JSONResponse({"event_id": str(event.id), "status": "SUCCEEDED"}, headers=DEPRECATION)


@router.get("/v1/event/{event_id}/")
async def event(event_id: str, request: Request, p: Principal = Depends(mem0_principal)) -> Response:
    state = request.app.state
    await service.count(state.db, "event", p)
    try:
        key = uuid.UUID(event_id)
    except ValueError:
        return _refused(service.Mem0Refused(404, "event not found"))
    async with state.db.tx() as s:
        found = await repo.get_event(s, p.account_id, key)
    if found is None:
        return _refused(service.Mem0Refused(404, "event not found"))
    return JSONResponse(service.event_out(found), headers=DEPRECATION)


@router.post("/v3/memories/search/")
async def search(body: SearchIn, request: Request, p: Principal = Depends(mem0_principal)) -> Response:
    state = request.app.state
    await service.count(state.db, "search", p, service.filter_agent(body.filters))
    try:
        found = await service.search(state.memory, p, body, state.settings.mem0_compat_profiles)
    except service.Mem0Refused as e:
        return _refused(e)
    except MemoryUnavailable as e:
        return _unreachable(e)
    return JSONResponse(found, headers=DEPRECATION)
