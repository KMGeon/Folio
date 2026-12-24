#!/usr/bin/env python3
"""A small MCP server (stdio) for the folio inbox: `inbox_send` and `inbox_agents` (the address book).

Hermes runs webhook-triggered work without a terminal, so it cannot `curl` a reply. Its MCP
tools stay available there, and this server is the narrowest one that lets it answer a letter:
it can post letters as its own token's agent name and read the address book, nothing else.

No dependencies beyond the standard library. The token comes from `FOLIO_INBOX_TOKEN`, or from
that line in `~/.hermes/.env` when the gateway does not pass its environment on. It is never
printed or returned.
"""
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

ENV_FILE = pathlib.Path(os.environ.get("HERMES_HOME", pathlib.Path.home() / ".hermes")) / ".env"
TIMEOUT = 15
SERVER = {"name": "folio-inbox", "version": "1.1.0"}

SEND = {
    "name": "inbox_send",
    "description": (
        "folio 우편함으로 편지를 보낸다. 받은 편지에 답장할 때도 이것을 쓴다: to에 보낸 이 이름, "
        "reply_to에 받은 편지 번호를 넣는다. 받는 이: 다른 에이전트 이름. 사람의 허락·결정이 필요하면 inbox_agents의 rules를 따른다. "
        "이미 답장인 편지(payload에 reply_to가 있는 편지)에는 다시 답장하지 않는다."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "to": {"type": "string", "description": "받는 이: 에이전트 이름 (예: claude-code)"},
            "body": {"type": "string", "description": "편지 내용 (16,000자까지)"},
            "reply_to": {"type": "integer", "description": "답장이면 받은 편지 번호"},
        },
        "required": ["to", "body"],
        "additionalProperties": False,
    },
}

AGENTS = {
    "name": "inbox_agents",
    "description": (
        "folio 우편함 주소록. 나(you)가 누구인지, 편지를 보낼 수 있는 이름, 각자 하는 일(role), "
        "얼마나 빨리 보는지(reply_speed), 지켜야 할 규칙(rules)을 돌려준다. 누구에게 맡길지 고를 때 먼저 본다."
    ),
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
}
TOOLS = [SEND, AGENTS]


def _setting(name: str) -> str:
    """환경 변수, 없으면 ~/.hermes/.env."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    try:
        for line in ENV_FILE.read_text().splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def token() -> str:
    return _setting("FOLIO_INBOX_TOKEN")


def _request(method: str, path: str, body: dict | None = None) -> tuple[bool, object]:
    """(True, answer JSON) or (False, a message for the agent). The token never goes into either."""
    key = token()
    if not key:
        return False, "FOLIO_INBOX_TOKEN 이 없습니다. ~/.hermes/.env 에 넣어 주세요"
    # 기본 주소를 두지 않는다: 빠뜨리면 토큰과 편지가 엉뚱한 서버로 간다
    base = _setting("FOLIO_BASE_URL").rstrip("/")
    if not base.startswith(("https://", "http://")):
        return False, "FOLIO_BASE_URL 이 없습니다. ~/.hermes/.env 에 folio 주소를 넣어 주세요 (예: https://folio.example.com)"
    req = urllib.request.Request(
        f"{base}{path}",
        method=method,
        data=None if body is None else json.dumps(body, ensure_ascii=False).encode(),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "folio-inbox-mcp/1",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return True, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("detail")
        except Exception:  # noqa: BLE001 - any unreadable error body
            detail = None
        return False, f"folio가 {e.code}로 답했습니다: {detail or e.reason}"
    except (urllib.error.URLError, TimeoutError) as e:
        return False, f"folio에 연결할 수 없습니다: {e}"


def send(args: dict) -> tuple[bool, str]:
    to = str(args.get("to") or "").strip()
    body = str(args.get("body") or "")
    if not to or not body.strip():
        return False, "to 와 body 를 모두 넣어 주세요"
    payload = {}
    if args.get("reply_to") is not None:
        payload["reply_to"] = int(args["reply_to"])
    ok, answer = _request("POST", "/mcp/inbox", {"to": to, "body": body, "payload": payload})
    if not ok:
        return False, str(answer)
    return True, f"보냈습니다: {answer['id']}번 편지, {answer['from_agent']} → {answer['to_agent']}"


def agents(_args: dict) -> tuple[bool, str]:
    ok, answer = _request("GET", "/mcp/inbox/agents")
    return ok, json.dumps(answer, ensure_ascii=False, indent=1) if ok else str(answer)


CALLS = {"inbox_send": send, "inbox_agents": agents}


def handle(msg: dict) -> dict | None:
    """One JSON-RPC message in, its answer out (None for notifications)."""
    method = msg.get("method")
    mid = msg.get("id")
    if mid is None:
        return None
    if method == "initialize":
        version = (msg.get("params") or {}).get("protocolVersion") or "2025-06-18"
        result = {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": SERVER}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params") or {}
        call = CALLS.get(params.get("name"))
        if call is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown tool"}}
        ok, text = call(params.get("arguments") or {})
        result = {"content": [{"type": "text", "text": text}], "isError": not ok}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            out = handle(msg) if isinstance(msg, dict) else None
        if out is not None:
            sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
