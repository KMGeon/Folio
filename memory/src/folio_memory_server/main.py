"""FastAPI 앱 조립: 기능 폴더마다 router 하나."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from folio_memory_server import __version__, container
from folio_memory_server.admin.router import router as admin_router
from folio_memory_server.ai.router import router as ai_router
from folio_memory_server.ai.runtime import Runtime
from folio_memory_server.ask.router import router as ask_router
from folio_memory_server.ingest.router import router as ingest_router
from folio_memory_server.mcp.router import router as mcp_router
from folio_memory_server.pages.router import router as pages_router
from folio_memory_server.privacy.router import router as privacy_router
from folio_memory_server.providers.base import NotConfigured
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.search.router import router as search_router
from folio_memory_server.shared.state import STATE
from folio_memory_server.standup.router import router as standup_router
from folio_memory_server.worklog.router import router as worklog_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    if "app" not in STATE:
        STATE["app"] = container.build()
        STATE["runtime"] = Runtime(STATE["app"])
    yield
    STATE.pop("runtime", None)
    if STATE.pop("owned", True) and "app" in STATE:
        STATE.pop("app").close()


def _not_configured(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=503)


def _provider_failed(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=502)


async def _refused_body(request: Request, e: Exception) -> Response:
    """AI 설정 요청에는 키가 들어 있다. 틀렸다는 답에 보낸 값을 되돌려 주지 않는다."""
    assert isinstance(e, RequestValidationError)
    if not request.url.path.startswith("/api/memory/ai"):
        return await request_validation_exception_handler(request, e)
    return JSONResponse({"detail": [{k: x[k] for k in ("type", "loc", "msg")} for x in e.errors()]}, status_code=422)


def create_app() -> FastAPI:
    api = FastAPI(title="folio-memory", version=__version__, lifespan=lifespan)
    routers = (
        admin_router,
        ai_router,
        search_router,
        ask_router,
        ingest_router,
        pages_router,
        privacy_router,
        standup_router,
        worklog_router,
        mcp_router,
    )
    for r in routers:
        api.include_router(r)
    api.add_exception_handler(NotConfigured, _not_configured)
    api.add_exception_handler(ProviderError, _provider_failed)
    api.add_exception_handler(RequestValidationError, _refused_body)
    return api


app = create_app()
