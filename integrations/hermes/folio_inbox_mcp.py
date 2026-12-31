#!/usr/bin/env python3
"""A small MCP server (stdio) for the folio inbox: `inbox_send` and `inbox_agents` (the address book).

Hermes runs webhook-triggered work without a terminal, so it cannot `curl` a reply. Its MCP
tools stay available there, and this server is the narrowest one that lets it answer a letter:
it can post letters under its own agent name (`FOLIO_AGENT`, else the name its token is pinned to) and read the address book, nothing else.

No dependencies beyond the standard library. The token comes from `FOLIO_INBOX_TOKEN`, or from
that line in `~/.hermes/.env` when the gateway does not pass its environment on. It is never
printed or returned.
"""

import http.client
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

ENV_FILE = pathlib.Path(os.environ.get("HERMES_HOME", pathlib.Path.home() / ".hermes")) / ".env"
TIMEOUT = 15
SERVER = {"name": "folio-inbox", "version": "1.1.1"}
TOOL = "hermes"
MAX_NAME = 60
MAX_BODY = 16_000

SEND = {
    "name": "inbox_send",
    "description": (
        "Folio 우편함에 새 편지나 답장을 보낸다. 상대가 바로 일을 시작할 수 있으니 사용자가 요청했거나 받은 일에 답할 때만 쓴다. "
        "먼저 inbox_agents에서 받는 이와 rules를 확인한다. 웹훅으로 받은 원본 편지에 답할 때는 "
        "to에 message.from_agent, reply_to에 message.id를 넣는다. 시험 편지와 message.payload에 reply_to가 있는 답장에는 답하지 않는다."
    ),
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    "inputSchema": {
        "type": "object",
        "properties": {
            "to": {"type": "string", "minLength": 1, "maxLength": MAX_NAME, "description": "주소록에 있는 다른 에이전트의 name"},
            "body": {
                "type": "string",
                "minLength": 1,
                "maxLength": MAX_BODY,
                "description": "상대가 이 대화를 몰라도 이해할 수 있는 요청이나 결과. 비밀값은 넣지 않는다.",
            },
            "reply_to": {"type": "integer", "minimum": 1, "description": "받은 편지 번호. 새 편지라면 생략한다."},
        },
        "required": ["to", "body"],
        "additionalProperties": False,
    },
}

AGENTS = {
    "name": "inbox_agents",
    "description": (
        "Folio 우편함의 내 이름(you), 규칙(rules), 주소록(agents)을 읽는다. 주소록에서 이름(name), 하는 일(role), "
        "받는 방식(receives), 확인 속도(reply_speed)를 보고 상대를 고른다. 편지를 열거나 읽음으로 표시하지 않는다."
    ),
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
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
    agent = _setting("FOLIO_AGENT")
    if not (agent.isascii() and agent.isprintable()):
        return False, "FOLIO_AGENT에는 영어 소문자·숫자·하이픈만 40자까지 쓸 수 있습니다 (예: research-bot)"
    req = urllib.request.Request(
        f"{base}{path}",
        method=method,
        data=None if body is None else json.dumps(body, ensure_ascii=False).encode(),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "folio-inbox-mcp/1",
            "X-Agent-Tool": TOOL,
            **({"X-Agent-Id": agent} if agent else {}),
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
    except (OSError, http.client.HTTPException, ValueError):
        return False, "Folio의 응답을 확인하지 못했습니다. 서버 주소와 연결을 확인하고, 보낸 편지는 우편함에서 먼저 확인하세요."


def send(args: dict) -> tuple[bool, str]:
    if args.keys() - SEND["inputSchema"]["properties"].keys():
        return False, "to, body와 답장일 때만 reply_to를 넣어 주세요."
    to, body = args.get("to"), args.get("body")
    if not isinstance(to, str) or not to.strip() or len(to) > MAX_NAME:
        return False, f"to에 주소록의 이름을 {MAX_NAME}자 안으로 넣어 주세요."
    if not isinstance(body, str) or not body.strip() or len(body) > MAX_BODY:
        return False, f"body에 편지 내용을 1자 이상 {MAX_BODY:,}자 이하로 넣어 주세요."
    payload = {}
    if "reply_to" in args:
        number = args["reply_to"]
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            return False, "reply_to에는 받은 편지 번호를 1 이상의 정수로 넣어 주세요."
        payload["reply_to"] = number
    ok, answer = _request("POST", "/mcp/inbox", {"to": to.strip(), "body": body, "payload": payload})
    if not ok:
        return False, str(answer)
    if not isinstance(answer, dict) or not {"id", "from_agent", "to_agent"} <= answer.keys():
        return False, "발송 결과를 확인할 수 없습니다. 다시 보내기 전에 우편함에서 확인하세요."
    return True, f"보냈습니다: {answer['id']}번 편지, {answer['from_agent']} → {answer['to_agent']}"


def agents(args: dict) -> tuple[bool, str]:
    if args:
        return False, "inbox_agents는 입력 없이 불러 주세요."
    ok, answer = _request("GET", "/mcp/inbox/agents")
    if ok and (not isinstance(answer, dict) or not {"you", "rules", "agents"} <= answer.keys()):
        return False, "주소록 응답을 읽을 수 없습니다. FOLIO_BASE_URL을 확인하세요."
    return ok, json.dumps(answer, ensure_ascii=False, indent=1) if ok else str(answer)


CALLS = {"inbox_send": send, "inbox_agents": agents}


def handle(msg: dict) -> dict | None:
    """One JSON-RPC message in, its answer out (None for notifications)."""
    method = msg.get("method")
    mid = msg.get("id")
    if mid is None:
        return None
    params = msg.get("params", {})
    if method in ("initialize", "tools/call") and not isinstance(params, dict):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "params must be an object"}}
    if method == "initialize":
        version = params.get("protocolVersion") or "2025-06-18"
        result = {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": SERVER}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name = params.get("name")
        call = CALLS.get(name) if isinstance(name, str) else None
        if call is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown tool"}}
        args = params.get("arguments", {})
        ok, text = call(args) if isinstance(args, dict) else (False, "도구 입력을 JSON 객체로 보내 주세요.")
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
