"""MCP (JSON-RPC over HTTP, streamable HTTP의 JSON 응답 방식). 도구 5개."""

from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from folio_memory_server.admin.auth import Principal
from folio_memory_server.ingest import chunks
from folio_memory_server.ingest.router import add_episode
from folio_memory_server.ingest.schemas import EpisodeIn
from folio_memory_server.pages.router import get_page, page_history
from folio_memory_server.search.router import _related, _search
from folio_memory_server.search.schemas import RecallIn, RelatedIn
from folio_memory_server.shared.deps import principal

router = APIRouter()


MCP_TOOLS = [
    {
        "name": "memory_search",
        "description": "folio 기억 깊은 검색. 기본은 페이지 + 아직 페이지에 안 들어간 노트.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 20},
                "profile": {"type": "string"},
                "type": {"type": "string", "enum": ["work", "entity", "playbook", "reference"]},
                "repo": {"type": "string"},
                "include_evidence": {"type": "boolean"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_related",
        "description": "기억 하나와 뜻이 가까운 다른 기억. memory_search 결과의 id(예: page:3) 또는 페이지 type+slug.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "type": {"type": "string"},
                "slug": {"type": "string"},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 20},
                "profile": {"type": "string"},
                "repo": {"type": "string"},
                "include_evidence": {"type": "boolean"},
            },
        },
    },
    {
        "name": "memory_page",
        "description": "주제 페이지 전체와 최근 변경 이력.",
        "inputSchema": {
            "type": "object",
            "properties": {"type": {"type": "string"}, "slug": {"type": "string"}, "profile": {"type": "string"}},
            "required": ["type", "slug"],
        },
    },
    {
        "name": "memory_remember",
        "description": "'기억해', '틀렸어, 이제 X야'를 기록한다. 몇 분 뒤 드림이 페이지에 반영.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "profile": {"type": "string"}, "repo": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "memory_history",
        "description": "'예전엔?' 질문: 페이지의 이전 버전들.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string"},
                "slug": {"type": "string"},
                "profile": {"type": "string"},
                "version": {"type": "integer"},
            },
            "required": ["type", "slug"],
        },
    },
]


def _mcp_call(p: Principal, name: str, args: dict) -> Any:
    if name == "memory_search":
        r = RecallIn(
            query=args["query"],
            top_k=min(int(args.get("top_k", 10)), 20),
            profile=args.get("profile"),
            repo=args.get("repo"),
            type=args.get("type"),
            include_evidence=bool(args.get("include_evidence")),
        )
        return _search(p, r)["results"]
    if name == "memory_related":
        try:
            rel = RelatedIn(
                id=args.get("id"),
                type=args.get("type"),
                slug=args.get("slug"),
                top_k=min(int(args.get("top_k", 5)), 20),
                profile=args.get("profile"),
                repo=args.get("repo"),
                include_evidence=bool(args.get("include_evidence")),
            )
        except (ValidationError, ValueError, TypeError) as e:
            raise HTTPException(422, f"잘못된 입력: {e}") from e
        return _related(p, rel)["results"]
    if name == "memory_page":
        return get_page(args["type"], args["slug"], args.get("profile"), None, p)
    if name == "memory_history":
        page = get_page(args["type"], args["slug"], args.get("profile"), None, p)["page"]
        return page_history(page["id"], args.get("version"), p)
    if name == "memory_remember":
        text = args["text"]
        key = "remember:" + chunks.sha(f"{text}|{int(time.time() // 60)}")[:32]
        return add_episode(
            EpisodeIn(
                body=text, idempotency_key=key, kind="event", profile=args.get("profile"), repo=args.get("repo"), agent=p.agent or "mcp"
            ),
            p,
        )
    raise HTTPException(404, f"unknown tool {name}")


def _jsonable(v):
    return json.loads(json.dumps(v, default=str, ensure_ascii=False))


@router.post("/mcp")
async def mcp(request: Request, p: Principal = Depends(principal)):
    msg = await request.json()
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return Response(status_code=202)
    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "folio-memory", "version": "0.1.0"},
        }
    elif method == "tools/list":
        result = {"tools": MCP_TOOLS}
    elif method == "ping":
        result = {}
    elif method == "tools/call":
        try:
            data = await run_in_threadpool(_mcp_call, p, str(params.get("name") or ""), params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(_jsonable(data), ensure_ascii=False)}], "isError": False}
        except HTTPException as e:
            result = {"content": [{"type": "text", "text": str(e.detail)}], "isError": True}
    else:
        return JSONResponse({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}})
    return JSONResponse({"jsonrpc": "2.0", "id": mid, "result": result})
