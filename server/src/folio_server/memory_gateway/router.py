"""`/memory/{path}` → memory `/{path}`, the same shape both ways (CONTRACTS 4장).

The server signs the caller in first (a token, or the browser session), drops every
`X-Folio-*` header the caller sent, and adds its own (memory_gateway/service.py).
Both ways stream: the request body goes on chunk by chunk (cut off past MEMORY_MAX_BODY, e.g. a
session upload to /api/sessions/{id}/lines), the answer comes back as it arrives (/mcp event streams).
No path is special: /memory/<path> is memory /<path>, 1:1 (CONTRACTS 3·4장).
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from urllib.parse import unquote

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask

from folio_server.auth.deps import any_principal
from folio_server.auth.principal import Principal
from folio_server.auth.rbac import permits
from folio_server.memory_gateway.service import FOLIO_PREFIX, MemoryClient

router = APIRouter()
logger = logging.getLogger(__name__)

PREFIX = "/memory"
AI_SETTINGS = "/api/memory/ai"
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
# Never forwarded: hop-by-hop, the caller's credentials and cookies, and what httpx sets itself.
_DROP_REQUEST = frozenset(
    {
        "host",
        "connection",
        "keep-alive",
        "proxy-authorization",
        "proxy-connection",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
        "content-length",
        "authorization",
        "x-api-key",
        "cookie",
        "forwarded",
        "x-forwarded-host",
        "x-forwarded-proto",
        "x-real-ip",
    }
)
_DROP_RESPONSE = frozenset(
    {"connection", "keep-alive", "proxy-authenticate", "te", "trailer", "transfer-encoding", "upgrade", "set-cookie", "server", "date"}
)


def _refuse(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def upstream_path(request: Request) -> str | None:
    """The raw (still percent-encoded) path after /memory, or None when it is unsafe to pass on."""
    raw = request.scope.get("raw_path")
    full = raw.decode("latin-1") if raw else request.url.path
    full = full.split("?", 1)[0]
    if not full.startswith(PREFIX + "/"):
        return None
    rest = full[len(PREFIX) :]
    decoded = unquote(rest)
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in decoded):  # "/ai%0A" is another path here but the same route in memory
        return None
    if "\\" in decoded or "#" in decoded or any(seg in (".", "..") for seg in decoded.split("/")):
        return None
    if "%2f" in rest.lower():  # an encoded slash would be routed differently by memory
        return None
    return rest


def is_ai_settings(rest: str) -> bool:
    """AI provider keys and models: a person's to change. An admin's agent token carries admin rights
    in memory, so without this any agent could swap the keys or the models."""
    path = re.sub(r"/+", "/", unquote(rest)).lower()
    return path == AI_SETTINGS or path.startswith(AI_SETTINGS + "/")


class BodyTooLarge(Exception):
    """The caller sent more than MEMORY_MAX_BODY bytes."""


def _too_large(request: Request, limit: int) -> bool:
    declared = request.headers.get("content-length")
    return bool(declared and declared.isdigit() and int(declared) > limit)


async def _stream_body(request: Request, limit: int) -> AsyncIterator[bytes]:
    """The request body as it arrives, passed on chunk by chunk; stops once it passes `limit`."""
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise BodyTooLarge()
        if chunk:
            yield chunk


def _forward_headers(request: Request) -> dict[str, str]:
    out: dict[str, str] = {}
    for name, value in request.headers.items():
        low = name.lower()
        if low in _DROP_REQUEST or low.startswith(FOLIO_PREFIX):
            continue
        out[low] = f"{out[low]}, {value}" if low in out else value
    return out


@router.api_route(PREFIX + "/{path:path}", methods=METHODS, include_in_schema=False)
async def gateway(path: str, request: Request, p: Principal = Depends(any_principal)) -> Response:
    rest = upstream_path(request)
    if rest is None:
        return _refuse(404, "찾을 수 없는 경로입니다")
    if is_ai_settings(rest) and not (p.via == "session" and permits(p.role, "system:manage")):
        return _refuse(403, "AI 설정은 관리자가 로그인한 브라우저에서만 바꿀 수 있습니다")
    client: MemoryClient = request.app.state.memory
    settings = request.app.state.settings
    limit = settings.memory_max_body
    if _too_large(request, limit):
        return _refuse(413, "요청 본문이 너무 큽니다")
    has_body = request.method in ("POST", "PUT", "PATCH", "DELETE")
    headers = {**_forward_headers(request), **client.headers(p)}
    upstream = client.http.build_request(
        request.method,
        client.base + rest,
        params=request.url.query.encode("latin-1") or None,
        content=_stream_body(request, limit) if has_body else None,
        headers=headers,
        timeout=client.timeout,
    )
    try:
        resp = await client.http.send(upstream, stream=True)
    except BodyTooLarge:
        return _refuse(413, "요청 본문이 너무 큽니다")
    except httpx.TimeoutException:
        return _refuse(504, "기억 서버 응답이 너무 늦습니다")
    except httpx.RequestError:
        return _refuse(502, "기억 서버에 연결할 수 없습니다")
    out_headers = {k: v for k, v in resp.headers.items() if k.lower() not in _DROP_RESPONSE}
    return StreamingResponse(
        resp.aiter_raw(),
        status_code=resp.status_code,
        headers=out_headers,
        background=BackgroundTask(resp.aclose),
    )
