"""FastAPI 앱 조립: 기능 폴더마다 router 하나."""

from __future__ import annotations

from fastapi import FastAPI

from folio_memory_server import __version__
from folio_memory_server.admin.router import router as admin_router
from folio_memory_server.ingest.router import router as ingest_router
from folio_memory_server.mcp.router import router as mcp_router
from folio_memory_server.pages.router import router as pages_router
from folio_memory_server.privacy.router import router as privacy_router
from folio_memory_server.search.router import router as search_router
from folio_memory_server.shared.state import lifespan
from folio_memory_server.standup.router import router as standup_router


def create_app() -> FastAPI:
    api = FastAPI(title="folio-memory", version=__version__, lifespan=lifespan)
    for r in (admin_router, search_router, ingest_router, pages_router, privacy_router, standup_router, mcp_router):
        api.include_router(r)
    return api


app = create_app()
