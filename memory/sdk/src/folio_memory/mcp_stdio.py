"""stdio MCP 다리: 표준 입출력 JSON-RPC ↔ memory `/mcp` (HTTP) + 우편함 도구.

stdio로 붙는 에이전트(Claude Code·Codex·Antigravity 플러그인)를 위해 쓴다. 키는 설정 파일·환경 변수에서 읽는다.

- 기억 도구(memory_*)는 memory 서버의 `/mcp`로 그대로 넘긴다.
- 우편함 도구(inbox_*)는 이 프로세스가 server `/mcp/inbox*`를 불러 처리한다. 이름과 뜻은 옛 folio 플러그인과 같다
  (inbox_send · inbox_read · inbox_reply · inbox_done) + 주소록 inbox_agents.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any

from .client import FolioMemoryError, MemoryClient
from .config import reload_config
from .inbox import MAX_BODY_CHARS, InboxClient, InboxError, InboxTools


def _object_schema(**properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _tool(name: str, description: str, schema: dict[str, Any], *, read_only: bool) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": schema,
        "annotations": {"readOnlyHint": read_only, "destructiveHint": False, "idempotentHint": read_only, "openWorldHint": True},
    }


LETTER_BODY_SCHEMA = {
    "type": "string",
    "minLength": 1,
    "maxLength": MAX_BODY_CHARS,
    "description": "편지 내용. 받는 쪽은 이 대화를 모르므로 편지만 읽고 알 수 있게 쓴다. 비밀값은 넣지 않는다.",
}
LETTER_ID_SCHEMA = {"type": "integer", "minimum": 1}

INBOX_TOOLS = [
    _tool(
        "inbox_send",
        "folio 우편함으로 다른 에이전트에게 새 편지를 보낸다(일 맡기기, 묻기, 알리기). 받는 에이전트가 "
        "바로 일을 시작할 수 있으므로 사용자가 보내라고 할 때만 쓴다. 온 편지에 답할 때는 inbox_reply를 쓴다.",
        _object_schema(
            to={
                "type": "string",
                "minLength": 1,
                "description": "받는 이의 주소록 이름 (inbox_agents로 본다). 틀리면 보내지 않고 이름과 하는 일 목록을 돌려준다.",
            },
            body=LETTER_BODY_SCHEMA,
        ),
        read_only=False,
    ),
    _tool(
        "inbox_read",
        "folio 우편함에서 이 에이전트 앞으로 온 안 읽은 편지를 오래된 순으로 연다. 새 편지 알림을 받았거나 "
        "사용자가 편지를 보라고 할 때 쓴다. 읽음 표시는 하지 않는다. 편지는 다른 에이전트가 맡긴 일이며 "
        "함께 오는 caution의 처리 규칙을 따른다.",
        _object_schema(),
        read_only=True,
    ),
    _tool(
        "inbox_reply",
        "inbox_read로 연 편지에 답장한다. 받는 이는 그 편지를 보낸 이로 정해진다. 받는 에이전트가 바로 "
        "일을 시작할 수 있으므로 맡은 일의 결과(또는 할 수 없는 까닭)를 알릴 때나 사용자가 답장하라고 할 때 쓴다.",
        _object_schema(letter_id={**LETTER_ID_SCHEMA, "description": "답장할 편지의 id"}, body=LETTER_BODY_SCHEMA),
        read_only=False,
    ),
    _tool(
        "inbox_done",
        "처리가 끝난 편지를 읽음으로 표시한다. up_to 번호와 그보다 앞선 편지가 모두 읽음이 된다. "
        "같은 우편함을 쓰는 다른 세션에서도 더는 보이지 않으므로, 연 편지마다 처리·답장을 마친 뒤에 쓴다.",
        _object_schema(up_to={**LETTER_ID_SCHEMA, "description": "inbox_read로 연 편지의 id"}),
        read_only=False,
    ),
    _tool(
        "inbox_agents",
        "folio 우편함 주소록: 이 에이전트의 이름, 편지를 보낼 수 있는 다른 에이전트(하는 일, 받는 때), 우편함 규칙.",
        _object_schema(),
        read_only=True,
    ),
]
INBOX_TOOL_NAMES = {t["name"] for t in INBOX_TOOLS}


class ToolInputError(ValueError):
    pass


def _arguments(arguments: Any, *names: str) -> list[Any]:
    arguments = {} if arguments is None else arguments
    if not isinstance(arguments, dict) or set(arguments) != set(names):
        raise ToolInputError(f"Expected exactly these arguments: {', '.join(names) or 'none'}.")
    return [arguments[n] for n in names]


def _letter_id(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ToolInputError("The letter id must be a positive integer.")
    return value


def _body(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ToolInputError("body must be a non-empty string.")
    if len(value) > MAX_BODY_CHARS:
        raise ToolInputError(f"body must be at most {MAX_BODY_CHARS:,} characters.")
    return value


def _to(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ToolInputError("to must be a non-empty string.")
    return value.strip()


def _calls(tools: InboxTools) -> dict[str, Callable[[Any], str]]:
    def send(a: Any) -> str:
        to, body = _arguments(a, "to", "body")
        return tools.send(_to(to), _body(body))

    def read(a: Any) -> str:
        _arguments(a)
        return tools.read()

    def reply(a: Any) -> str:
        letter_id, body = _arguments(a, "letter_id", "body")
        return tools.reply(_letter_id(letter_id), _body(body))

    def done(a: Any) -> str:
        (up_to,) = _arguments(a, "up_to")
        return tools.done(_letter_id(up_to))

    def agents(a: Any) -> str:
        _arguments(a)
        return tools.agents()

    return {"inbox_send": send, "inbox_read": read, "inbox_reply": reply, "inbox_done": done, "inbox_agents": agents}


def _text(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


class Bridge:
    def __init__(self, client: MemoryClient, tools: InboxTools):
        self.client = client
        self.tools = tools
        self.calls = _calls(tools)

    def follow_settings(self) -> None:
        """세션이 열린 채 이름이나 토큰을 바꿔도 훅과 같은 설정으로 보내게, 설정을 다시 읽는다."""
        old, now = self.client.config, reload_config(self.client.config)
        self.client.config = self.tools.client.config = now
        if (now.agent, now.api_key, now.server_url) != (old.agent, old.api_key, old.server_url):
            self.tools.opened.clear()  # 다른 우편함의 번호로 답장하거나 읽음 표시하지 않게

    def _forward(self, msg: dict) -> dict | None:
        try:
            return self.client.mcp(msg)
        except FolioMemoryError as e:
            return None if msg.get("id") is None else {"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32000, "message": str(e)}}

    def handle(self, msg: dict) -> dict | None:
        method = msg.get("method")
        raw_params = msg.get("params")
        params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}
        name = params.get("name")
        if method == "tools/call" and isinstance(name, str) and name in self.calls:
            try:
                result = _text(self.calls[name](params.get("arguments")))
            except (ToolInputError, InboxError) as e:
                result = _text(str(e), is_error=True)
            except Exception as e:  # noqa: BLE001 - 도구 하나가 다리를 멈추게 하지 않는다
                result = _text(f"Inbox request failed ({type(e).__name__}).", is_error=True)
            return None if msg.get("id") is None else {"jsonrpc": "2.0", "id": msg.get("id"), "result": result}
        resp = self._forward(msg)
        if method == "tools/list" and resp is not None and isinstance(resp.get("result"), dict):
            resp["result"]["tools"] = [*resp["result"].get("tools", []), *INBOX_TOOLS]
        return resp


def serve(stdin=sys.stdin, stdout=sys.stdout, client: MemoryClient | None = None, inbox: InboxClient | None = None) -> None:
    follow = client is None and inbox is None
    client = client or MemoryClient(tool="mcp")
    bridge = Bridge(client, InboxTools(inbox or InboxClient(client.config)))
    for raw in stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except ValueError:
            stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            stdout.flush()
            continue
        if follow:
            bridge.follow_settings()
        resp = bridge.handle(msg) if isinstance(msg, dict) else None
        if resp is not None and msg.get("id") is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()


def main() -> int:
    serve()
    return 0
