"""App assembly: settings → database → auth → features."""

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from http.cookiejar import CookieJar, DefaultCookiePolicy
from importlib.metadata import version

import httpx
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from folio_server.accounts.router import router as accounts_router
from folio_server.agents.service import Agents
from folio_server.auth.deps import parse_tailnet_signal_map
from folio_server.auth.google import GoogleOAuth
from folio_server.auth.password_router import router as password_router
from folio_server.auth.passwords import Passwords
from folio_server.auth.router import router as auth_router
from folio_server.auth.session import SessionAuthenticator
from folio_server.auth.token_auth import RETRY_AFTER_SECONDS, TokenAuthenticator
from folio_server.auth.tokens_router import router as tokens_router
from folio_server.config import Settings
from folio_server.db.engine import Database
from folio_server.db.migrate import check_current, migrate
from folio_server.inbox.repo import InboxStore
from folio_server.inbox.router import router as inbox_router
from folio_server.jobs import scheduler
from folio_server.jobs.alerts import mailer_from
from folio_server.jobs.catalog import load_catalog
from folio_server.jobs.repo import JobStore
from folio_server.jobs.router import router as jobs_router
from folio_server.mcp.router import router as mcp_router
from folio_server.memory_gateway.router import router as memory_router
from folio_server.memory_gateway.service import MemoryClient
from folio_server.shared.errors import StoreUnavailable
from folio_server.usage.router import router as usage_router

VERSION = version("folio-server")
logger = logging.getLogger(__name__)

health_router = APIRouter()


@health_router.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": VERSION}


ROUTERS = (
    health_router,
    auth_router,
    password_router,
    tokens_router,
    accounts_router,
    jobs_router,
    inbox_router,  # before mcp: /mcp/inbox* is the inbox's
    mcp_router,
    memory_router,
    usage_router,
)


async def refused_body(request: Request, exc: RequestValidationError) -> Response:
    """The usual 422, without repeating what was sent: these bodies carry passwords and keys."""
    if not request.url.path.startswith("/api/"):
        return await request_validation_exception_handler(request, exc)
    errors = [{k: v for k, v in e.items() if k in ("type", "loc", "msg")} for e in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


async def store_unavailable(_: Request, exc: StoreUnavailable) -> Response:
    """The database cannot be reached: the same 503 from every route, so no route has to catch it."""
    logger.warning("store_unavailable error=%s", exc)
    return JSONResponse({"detail": "저장소에 연결할 수 없습니다"}, status_code=503, headers={"Retry-After": RETRY_AFTER_SECONDS})


def _new_app(lifespan=None) -> FastAPI:
    """The app with every route and no state: what create_app runs and what the OpenAPI document describes."""
    app = FastAPI(title="folio-server", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
    app.add_exception_handler(RequestValidationError, refused_body)  # pyright: ignore[reportArgumentType]
    app.add_exception_handler(StoreUnavailable, store_unavailable)  # pyright: ignore[reportArgumentType]
    for router in ROUTERS:
        app.include_router(router)
    return app


def openapi_schema() -> dict:
    """The OpenAPI document of every route, without settings, a database or a jobs file.

    The web generates its API types from this (`folio-server openapi`).
    """
    return _new_app().openapi()


def create_app(settings: Settings | None = None, *, run_scheduler: bool = True) -> FastAPI:
    settings = settings or Settings()  # pyright: ignore[reportCallIssue]
    url = settings.server_database_url.get_secret_value()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.migrate_on_start:
            await asyncio.to_thread(migrate, url)
        await asyncio.to_thread(check_current, url)
        app.state.db = Database(url)
        app.state.http = httpx.AsyncClient(timeout=30.0, follow_redirects=False)
        # memory: its own client whose cookie jar refuses every cookie, so nothing one caller's
        # answer set is ever replayed on another caller's request.
        app.state.memory_http = httpx.AsyncClient(follow_redirects=False, cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])))
        app.state.memory = MemoryClient(
            app.state.memory_http, settings.memory_url, settings.memory_service_key.get_secret_value(), settings.memory_timeout
        )
        app.state.token_auth = TokenAuthenticator(app.state.db, settings.token_cache_ttl)
        app.state.agents = Agents(app.state.db)
        app.state.session_auth = SessionAuthenticator(app.state.db, settings.session_days)
        app.state.passwords = Passwords()
        app.state.google = GoogleOAuth(
            app.state.http,
            settings.google_client_id,
            settings.google_client_secret.get_secret_value(),
            settings.public_url + "/api/auth/google/callback",
        )
        app.state.job_store = JobStore(app.state.db)
        app.state.inbox_store = InboxStore(app.state.db)
        app.state.mailer = mailer_from(settings)
        clock = asyncio.create_task(scheduler.loop(app)) if run_scheduler else None
        try:
            yield
        finally:
            tasks = [t for t in (clock, *app.state.job_tasks.values(), *app.state.background) if t is not None]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await app.state.token_auth.drain()
            await app.state.agents.drain()
            await app.state.memory_http.aclose()
            await app.state.http.aclose()
            await app.state.db.close()

    app = _new_app(lifespan)
    app.state.settings = settings
    app.state.catalog = load_catalog(settings.folio_jobs_file, settings.folio_timezone)  # a bad jobs file stops the start
    app.state.tailnet_signal = parse_tailnet_signal_map(settings.tailnet_signal_map)
    app.state.clock = time.monotonic
    app.state.mailer = None
    app.state.job_tasks = {}  # jobs that live in this process, one task each
    app.state.job_unreported = set()  # those running right now whose start could not be recorded
    app.state.cleanup_done = None  # the daily slot already taken care of
    app.state.judged_at = None  # when this process last looked at every job
    app.state.listening_since = None  # since when its looks have come without a pause
    app.state.alerted = {}  # (kind, key) -> the state change this process already mailed
    app.state.started_at = datetime.now(UTC)
    app.state.background = set()  # webhook deliveries after the answer
    return app
