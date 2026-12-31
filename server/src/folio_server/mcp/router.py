"""Remote MCP endpoint (Streamable HTTP, stateless JSON) for cloud connectors such as Claude.

`POST /mcp/connector` speaks JSON-RPC 2.0. Auth is a folio token (`Authorization: Bearer folio_...`
or `X-API-Key`) with the `memory` scope. The tools call the memory service as that token
(memory_gateway/service.py): search → POST /api/memory/recall, add → POST /api/memory/episodes,
brief → GET /api/memory/brief, update_brief → PUT /api/memory/brief (this agent's own scope only).
The token's profile lock holds there too, and so does the agent the request says (`X-Agent-Id`).
"""

import hashlib
import json
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from folio_memory.brief_file import NOTICE
from folio_server.auth.deps import memory_agent
from folio_server.auth.principal import Principal
from folio_server.memory_gateway.service import MEMORY_API, MemoryClient, MemoryUnavailable

router = APIRouter()

PATH = "/mcp/connector"
SERVER_INFO = {"name": "folio-memory", "version": "2.0.0"}
SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_AGENT = "claude-connector"  # the tool a memory was saved or searched with; who did it is X-Folio-Agent
MAX_TOP_K = 20  # memory's recall takes 1..20
MAX_BODY = 1024 * 1024
BRIEF_LIMIT = 6000  # memory's limit for one brief scope

TOOLS = [
    {
        "name": "search_memories",
        "description": "Search the user's saved memories (decisions, preferences, project knowledge). "
        "Use before answering questions that may depend on past context. "
        "A result that is a summary page may be followed by `evidence note` lines: the original notes "
        "behind it, which keep the exact numbers, dates and names.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for, in natural language."},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_TOP_K, "default": 8},
                "repo": {"type": "string", "description": "Optional project/repository name to narrow the search."},
            },
            "required": ["query"],
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "add_memory",
        "description": "Save a fact worth remembering across conversations (a decision, preference, or result).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The fact to remember, as one or two sentences."},
                "said_by_user": {
                    "type": "boolean",
                    "description": "true if the user said or corrected this themselves, false if you summed it up or guessed it.",
                },
                "repo": {"type": "string", "description": "Optional project/repository name it belongs to."},
            },
            "required": ["text"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
    {
        "name": "get_brief",
        "description": "Read the user's standing brief: the shared part (who the user is and what they prefer, for reference) "
        "plus this agent's own part (its instructions). Read it once at the start of a conversation.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "update_brief",
        "description": "Rewrite this agent's own part of the brief (rules that fit only this agent: paths, tools, settings), "
        "the way you would edit your own CLAUDE.md. The shared part is updated automatically from the user's conversations, "
        "not with this tool. Read get_brief first; `body` is the whole new text of this agent's part: keep the lines you read and "
        "change or add only what changed. It applies from the next conversation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string", "maxLength": BRIEF_LIMIT, "description": "The whole new text of this agent's part."},
                "base_version": {"type": "integer", "minimum": 0, "description": "The version get_brief showed for this agent's part."},
            },
            "required": ["body", "base_version"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
]


def _result(mid: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _error(mid: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _tool_text(text: str, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _str_arg(args: dict, name: str) -> str | None:
    value = args.get(name)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _repo_arg(args: dict) -> str | None:
    """`agent_id` is another name for `repo`, not listed: connectors set up with it keep working. It never names an agent."""
    return _str_arg(args, "repo") or _str_arg(args, "agent_id")


async def _memory(request: Request, p: Principal, method: str, path: str, body: dict | None = None) -> tuple[int, Any]:
    memory: MemoryClient = request.app.state.memory
    return await memory.call_json(p, method, MEMORY_API + path, json=body)


def _evidence_lines(row: dict) -> list[str]:
    """The notes behind a page result, one line each (memory sends them as `evidence`; older versions send none).

    Not indented: a page's text is several lines, and an indented line would read as a detail of its last bullet.
    """
    notes = row.get("evidence")
    lines = []
    for note in notes if isinstance(notes, list) else []:
        if not isinstance(note, dict) or not isinstance(note.get("text"), str):
            continue
        text = " ".join(note["text"].split())
        when = note.get("date")
        dated = f" ({when[:10]})" if isinstance(when, str) and when else ""
        if text:
            lines.append(f"evidence note{dated}: {text}")
    return lines


def _format_search(data: Any) -> str:
    rows = data.get("results") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        return "No matching memories."
    lines = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            continue
        text = row.get("text") or ""
        title = row.get("title") or ""
        where = row.get("repo") or row.get("page") or ""
        when = (row.get("date") or "")[:10]
        meta = ", ".join(x for x in (where, when) if x)
        head = f"[{title}] " if title else ""
        lines.append(f"{i}. {head}{text}" + (f" ({meta})" if meta else ""))
        lines += _evidence_lines(row)
    return "\n".join(lines) or "No matching memories."


def _format_brief(data: Any) -> str:
    if not isinstance(data, dict):
        return "No brief."
    agent = data.get("agent") or "this agent"
    version = data.get("agent_version") or 0
    shared, own = ((data.get(k) or "").strip() for k in ("shared", "agent_body"))
    # `#` for the parts: the text inside them has `##` headings of its own.
    parts = [f"# Shared\n{NOTICE}\n\n{shared}"] if shared else []
    if own:
        parts.append(f"# For {agent} (version {version})\n{own}")
    elif data.get("agent"):
        parts.append(f"# For {agent} (version {version})\n(empty: update_brief can fill it)")
    return "\n\n".join(parts) or "No brief yet."


async def _call_tool(request: Request, p: Principal, name: str, args: dict) -> dict:
    if name == "search_memories":
        query = _str_arg(args, "query")
        if not query:
            return _tool_text("`query` is required.", True)
        limit = args.get("limit", 8)
        if not isinstance(limit, int) or isinstance(limit, bool):
            limit = 8
        body: dict[str, Any] = {"query": query[:4000], "top_k": max(1, min(limit, MAX_TOP_K)), "agent": DEFAULT_AGENT}
        repo = _repo_arg(args)
        if repo:
            body["repo"] = repo
        status, data = await _memory(request, p, "POST", "/recall", body)
        if status != 200:
            return _tool_text(f"Memory search failed (HTTP {status}).", True)
        return _tool_text(_format_search(data))

    if name == "add_memory":
        text = _str_arg(args, "text")
        if not text:
            return _tool_text("`text` is required.", True)
        repo = _repo_arg(args)
        said = args.get("said_by_user")
        origin = ("user" if said else "inferred") if isinstance(said, bool) else None
        # The origin is part of the key: the user's own words are not a duplicate of an earlier guess.
        same = f"{repo}|{text}" + (f"|{origin}" if origin else "")
        key = "mcp:" + hashlib.sha256(same.encode()).hexdigest()[:40]
        body = {"body": text[:20000], "idempotency_key": key, "kind": "event", "agent": DEFAULT_AGENT}
        if origin:  # an older memory ignores it
            body["origin"] = origin
        if repo:
            body["repo"] = repo
        status, _ = await _memory(request, p, "POST", "/episodes", body)
        if status >= 400:
            return _tool_text(f"Saving the memory failed (HTTP {status}).", True)
        return _tool_text("Saved.")

    if name == "get_brief":
        status, data = await _memory(request, p, "GET", "/brief")
        if status != 200:
            return _tool_text(f"Reading the brief failed (HTTP {status}).", True)
        return _tool_text(_format_brief(data))

    if name == "update_brief":
        if not p.agent:
            return _tool_text("This request did not say its agent name (header X-Agent-Id), so it has no part of the brief to edit.", True)
        text, base = args.get("body"), args.get("base_version")
        if not isinstance(text, str) or len(text) > BRIEF_LIMIT:
            return _tool_text(f"`body` must be text of at most {BRIEF_LIMIT:,} characters.", True)
        if isinstance(base, bool) or not isinstance(base, int) or base < 0:
            return _tool_text("`base_version` is the version get_brief showed.", True)
        status, data = await _memory(request, p, "PUT", "/brief", {"scope": p.agent, "body": text, "base_version": base})
        if status != 200:
            return _tool_text(f"Updating the brief failed (HTTP {status}).", True)
        if isinstance(data, dict) and data.get("status") == "stale":
            return _tool_text("This part changed meanwhile. Read get_brief again and redo the edit.", True)
        return _tool_text(f"Updated {p.agent}'s part (version {data.get('brief_version') if isinstance(data, dict) else '?'}).")

    raise KeyError(name)


async def _handle(request: Request, p: Principal, msg: Any) -> dict | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request")
    method, mid = msg["method"], msg.get("id")
    is_notification = "id" not in msg
    raw_params = msg.get("params")
    params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}

    if is_notification:
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
        return _result(
            mid,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": "Long-term memory for this user. Search before answering questions "
                "about past work; save durable decisions and preferences.",
            },
        )
    if method == "ping":
        return _result(mid, {})
    if method == "tools/list":
        return _result(mid, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        raw_args = params.get("arguments")
        args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
        if not isinstance(name, str) or name not in {t["name"] for t in TOOLS}:
            return _error(mid, -32602, f"Unknown tool: {name}")
        try:
            return _result(mid, await _call_tool(request, p, name, args))
        except MemoryUnavailable as e:
            text = "The memory server timed out." if e.status == 504 else "The memory server is unreachable."
            return _result(mid, _tool_text(text, True))
    return _error(mid, -32601, f"Method not found: {method}")


async def _read_body(request: Request) -> bytes | None:
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(PATH)
async def connector(request: Request, p: Principal = Depends(memory_agent)) -> Response:
    raw = await _read_body(request)
    if raw is None:
        return JSONResponse(_error(None, -32600, "Request too large"), status_code=413)
    try:
        payload = json.loads(raw)
    except ValueError:
        return JSONResponse(_error(None, -32700, "Parse error"), status_code=400)

    if isinstance(payload, list):
        if not payload:
            return JSONResponse(_error(None, -32600, "Invalid Request"), status_code=400)
        out = [r for r in [await _handle(request, p, m) for m in payload] if r is not None]
        return JSONResponse(out) if out else Response(status_code=202)
    reply = await _handle(request, p, payload)
    return JSONResponse(reply) if reply is not None else Response(status_code=202)


@router.api_route(PATH, methods=["GET", "DELETE"], include_in_schema=False)
async def no_stream(p: Principal = Depends(memory_agent)) -> Response:
    """Stateless server: no server-initiated SSE stream and no sessions to end."""
    return Response(status_code=405, headers={"Allow": "POST"})
