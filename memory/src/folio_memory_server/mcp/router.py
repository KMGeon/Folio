"""MCP (JSON-RPC over HTTP, streamable HTTP의 JSON 응답 방식). 도구 7개."""

from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from folio_memory_server import __version__
from folio_memory_server.ingest import chunks
from folio_memory_server.ingest.router import add_episode
from folio_memory_server.ingest.schemas import EpisodeIn
from folio_memory_server.pages.router import brief, get_page, page_history, write_brief
from folio_memory_server.pages.schemas import BRIEF_LIMIT
from folio_memory_server.search.router import _related, _search
from folio_memory_server.search.schemas import RecallIn, RelatedIn
from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import principal

router = APIRouter()

NO_NAME = (
    "에이전트 이름을 밝히지 않은 요청이라 고칠 칸이 없습니다. 플러그인과 명령줄은 `folio-memory set-agent <이름>`으로 "
    "설정의 agent를 정하고, 직접 부를 때는 머리글 X-Agent-Id에 이름을 넣어 주세요."
)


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
            "properties": {
                "text": {"type": "string"},
                "said_by_user": {
                    "type": "boolean",
                    "description": "사용자가 직접 말했거나 고쳐 준 것이면 true, AI가 정리하거나 짐작한 것이면 false",
                },
                "profile": {"type": "string"},
                "repo": {"type": "string"},
            },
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
    {
        "name": "memory_brief",
        "description": "이 에이전트가 세션마다 읽는 브리프: 공용 칸(나 프로필: 사용자와 그 선호) + 이 에이전트 칸(지침)과 그 판 번호. "
        "에이전트 이름을 밝히지 않은 요청에는 공용 칸만 준다 (agent가 null). memory_brief_update로 고치기 전에 읽는다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "memory_brief_update",
        "description": "이 에이전트 칸(이 기기·에이전트에만 맞는 지침: 경로, 도구, 설정)을 고친다. 이 칸은 에이전트가 "
        "자기 CLAUDE.md처럼 관리한다. 공용 칸(사용자에 대한 것)과 다른 에이전트 칸은 고칠 수 없다. "
        "body는 고친 뒤 칸 전체 본문이다: memory_brief로 읽은 기존 줄을 남기고 바뀐 줄만 고치거나 더한다. "
        "다음 세션부터 적용된다. 에이전트 이름을 밝힌 요청만 쓸 수 있다: `folio-memory set-agent <이름>`, 직접 부를 때는 머리글 X-Agent-Id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string", "maxLength": BRIEF_LIMIT},
                "base_version": {"type": "integer", "minimum": 0, "description": "memory_brief로 읽은 agent_version"},
            },
            "required": ["body", "base_version"],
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
            agent="mcp",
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
        said = args.get("said_by_user")
        return add_episode(
            EpisodeIn(
                body=text,
                idempotency_key=key,
                kind="event",
                profile=args.get("profile"),
                repo=args.get("repo"),
                agent="mcp",
                origin="user" if said is True else "inferred" if said is False else None,
            ),
            p,
        )
    if name == "memory_brief":
        return brief(None, p)
    if name == "memory_brief_update":
        if not p.agent:
            raise HTTPException(422, NO_NAME)
        body, base = args.get("body"), args.get("base_version")
        if not isinstance(body, str) or len(body) > BRIEF_LIMIT:
            raise HTTPException(422, f"body는 {BRIEF_LIMIT:,}자 이하 글이어야 합니다.")
        if isinstance(base, bool) or not isinstance(base, int) or base < 0:
            raise HTTPException(422, "base_version은 memory_brief로 읽은 agent_version입니다.")
        out = write_brief(p, p.agent, body, base)
        if out.get("status") == "stale":
            raise HTTPException(409, "그사이 이 칸이 바뀌었습니다. memory_brief로 다시 읽고 고치세요.")
        return {**out, "scope": p.agent}
    raise HTTPException(404, f"unknown tool {name}")


def _jsonable(v: Any):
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
            "serverInfo": {"name": "folio-memory", "version": __version__},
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
