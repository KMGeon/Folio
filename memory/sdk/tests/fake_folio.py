"""시험용 작은 folio server: `/mcp/inbox*` (server/src/folio_server/inbox/router.py 와 같은 모양) + memory `/memory/mcp`.

실제 HTTP로 붙으므로 SDK의 주소 조립·머리글·오류 처리를 그대로 시험한다.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

KEY = "test-token"  # allow-secret: 시험용 가짜 토큰
ME = "claude-code"
MEMORY_TOOLS = [{"name": "memory_search", "description": "검색", "inputSchema": {"type": "object"}}]


class Server(ThreadingHTTPServer):
    # close()가 답하던 스레드까지 기다린다. 남겨 두면 pytest 가 끝나는 순간과 겹쳐 파이썬이 비정상 종료한다.
    daemon_threads = False


class FakeFolio:
    def __init__(self) -> None:
        self.letters: list[dict[str, Any]] = []
        self.sent: list[dict[str, Any]] = []
        self.calls: list[tuple[str, str]] = []
        self.profiles: dict[str, dict[str, Any]] = {}
        self.agents = [
            {"name": ME, "role": "코딩"},
            {"name": "muse", "role": "비서"},
            {"name": "hermes", "role": "조사"},
        ]
        self.fail_status: int | None = None  # 정하면 /mcp/inbox* 가 이 코드로 답한다
        self.delay = 0.0  # 정하면 /mcp/inbox* 가 이만큼(초) 늦게 답한다
        self.release: dict[str, Any] = {"plugin_version": None, "handoff_version": None, "released_at": None}
        self.next_id = 1
        folio = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self, status: int, body: Any) -> None:
                data = json.dumps(body, ensure_ascii=False).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except ConnectionError:
                    pass  # 늦은 답(delay)을 기다리지 않고 SDK 가 먼저 끊었다

            def _body(self) -> Any:
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n)) if n else None

            def _route(self, method: str) -> None:
                url = urlparse(self.path)
                folio.calls.append((method, self.path))
                body = self._body()
                if self.headers.get("X-API-Key") != KEY:
                    return self._answer(401, {"detail": "토큰이 없습니다"})
                if url.path == "/memory/mcp":
                    return self._answer(200, folio.memory_mcp(body))
                if not url.path.startswith("/mcp/inbox"):
                    return self._answer(404, {"detail": "Not Found"})
                if folio.delay:
                    time.sleep(folio.delay)
                if folio.fail_status:
                    return self._answer(folio.fail_status, {"detail": "막힘"})
                status, out = folio.inbox(method, url.path, parse_qs(url.query), body)
                self._answer(status, out)

            def do_GET(self) -> None:
                self._route("GET")

            def do_POST(self) -> None:
                self._route("POST")

            def do_PUT(self) -> None:
                self._route("PUT")

            def log_message(self, *args: Any) -> None:
                pass

        self.server = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    # ── 편지 놓기 ──
    def deliver(self, sender: str = "muse", body: str = "안녕", payload: dict | None = None) -> dict:
        letter = {
            "id": self.next_id,
            "from_agent": sender,
            "to_agent": ME,
            "body": body,
            "payload": payload or {},
            "created_at": "2026-12-21T00:00:00+00:00",
            "read_at": None,
            "read_via": None,
        }
        self.next_id += 1
        self.letters.append(letter)
        return letter

    # ── 주소들 ──
    def memory_mcp(self, msg: dict) -> dict | None:
        if msg.get("id") is None:
            return None
        if msg["method"] == "tools/list":
            return {"jsonrpc": "2.0", "id": msg["id"], "result": {"tools": list(MEMORY_TOOLS)}}
        return {"jsonrpc": "2.0", "id": msg["id"], "result": {"echo": msg["method"]}}

    def inbox(self, method: str, path: str, query: dict, body: Any) -> tuple[int, Any]:
        unread = [m for m in self.letters if m["read_at"] is None]
        if (method, path) == ("GET", "/mcp/inbox"):
            limit = int(query.get("limit", ["20"])[0])
            return 200, {"messages": unread[:limit], "has_more": len(unread) > limit}
        if (method, path) == ("POST", "/mcp/inbox/read"):
            marked = [m for m in unread if m["id"] <= body["up_to"]]
            for m in marked:
                m["read_at"], m["read_via"] = "2026-12-21T00:01:00+00:00", "pull"
            return 200, {"marked": len(marked)}
        if (method, path) == ("POST", "/mcp/inbox"):
            names = [a["name"] for a in self.agents]
            if body["to"] not in names:
                return 404, {"detail": f"'{body['to']}' 에이전트가 없습니다. 보낼 수 있는 곳: {', '.join(names)}"}
            self.sent.append(body)
            return 201, {
                "id": 100 + len(self.sent),
                "from_agent": ME,
                "to_agent": body["to"],
                "body": body["body"],
                "payload": body["payload"],
            }
        if (method, path) == ("GET", "/mcp/inbox/agents"):
            return 200, {
                "you": ME,
                "rules": ["받는 이는 agents의 name 가운데 하나다."],
                "agents": [
                    {**a, "receives": "pull", "reply_speed": "몇 초 안에", "last_seen": None, "is_you": a["name"] == ME}
                    for a in self.agents
                ],
            }
        if (method, path) == ("GET", "/mcp/inbox/release"):
            return 200, dict(self.release)
        if (method, path) == ("PUT", "/mcp/inbox/me"):
            self.profiles[ME] = {**self.profiles.get(ME, {}), **body}
            return 200, {"agent": ME, **self.profiles[ME]}
        return 404, {"detail": "Not Found"}
