"""시험용 작은 folio server: `/mcp/inbox*` (server/src/folio_server/inbox/router.py 와 같은 모양) + memory `/memory/mcp`.

실제 HTTP로 붙으므로 SDK의 주소 조립·머리글·오류 처리를 그대로 시험한다.
에이전트는 server와 같은 규칙으로 요청마다 정한다: 토큰에 고정된 이름과 머리글 `X-Agent-Id`.
"""

from __future__ import annotations

import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

KEY = "test-token"  # allow-secret: 시험용 가짜 토큰
OPEN_KEY = "test-open-token"  # allow-secret: 에이전트를 고정하지 않은 가짜 토큰
ME = "claude-code"  # KEY에 고정된 에이전트
NAME_RULE = "에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다 (예: laptop). 'me'와 'shared'는 쓸 수 없습니다"
NEEDS_NAME = (
    "에이전트 이름을 정해 주세요. 우편함은 이름을 밝힌 요청만 쓸 수 있습니다. "
    "플러그인과 명령줄은 설정의 agent(set-agent <이름>)에, 직접 부를 때는 머리글 X-Agent-Id에 적습니다"
)
OWNER = "사용자님"  # server 설정 folio_owner_name의 처음 값


def retired_text(name: str) -> str:
    return f"'{name}'은(는) 꺼 둔 에이전트입니다. folio 웹의 우편함에서 다시 켤 수 있습니다"


MEMORY_TOOLS = [{"name": "memory_search", "description": "검색", "inputSchema": {"type": "object"}}]


class Server(ThreadingHTTPServer):
    # close()가 답하던 스레드까지 기다린다. 남겨 두면 pytest 가 끝나는 순간과 겹쳐 파이썬이 비정상 종료한다.
    daemon_threads = False


class FakeFolio:
    def __init__(self) -> None:
        self.letters: list[dict[str, Any]] = []
        self.sent: list[dict[str, Any]] = []
        self.calls: list[tuple[str, str]] = []
        self.tokens: dict[str, str | None] = {KEY: ME, OPEN_KEY: None}  # 토큰 → 고정된 에이전트
        self.retired: set[str] = set()
        self.profiles: dict[str, dict[str, Any]] = {}
        self.agents: list[dict[str, Any]] = [
            {"name": ME, "role": "코딩"},
            {"name": "research-bot", "role": "비서"},
            {"name": "home-server", "role": "조사"},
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
                key = self.headers.get("X-API-Key")
                if key not in folio.tokens:
                    return self._answer(401, {"detail": "유효하지 않은 토큰" if key else "토큰이 필요합니다"})
                refused, agent = folio.agent_of(folio.tokens[key], (self.headers.get("X-Agent-Id") or "").strip())
                if refused:
                    return self._answer(refused, {"detail": agent})
                if url.path == "/memory/health":
                    return self._answer(200, {"ok": True, "chunks": 0})
                if url.path == "/memory/mcp":
                    return self._answer(200, folio.memory_mcp(body))
                if not url.path.startswith("/mcp/inbox"):
                    return self._answer(404, {"detail": "Not Found"})
                if folio.delay:
                    time.sleep(folio.delay)
                if folio.fail_status:
                    return self._answer(folio.fail_status, {"detail": "막힘"})
                if not agent or agent == "me":  # me는 웹에서 쓰는 사람의 이름이다
                    return self._answer(403, {"detail": NEEDS_NAME})
                status, out = folio.inbox(agent, method, url.path, parse_qs(url.query), body)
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

    # ── 요청의 에이전트 ──
    def agent_of(self, pinned: str | None, claimed: str) -> tuple[int, str | None]:
        """(0, 이름 또는 None) 또는 (거절 코드, 글)."""
        if pinned and claimed and claimed != pinned:
            return 403, (
                f"이 토큰은 에이전트 '{pinned}'로 고정되어 있어 '{claimed}'(으)로 쓸 수 없습니다. "
                f"설정의 에이전트 이름을 '{pinned}'로 맞추거나 지워 주세요"
            )
        if not pinned and claimed and (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", claimed) or claimed in ("me", "shared")):
            return 422, NAME_RULE
        name = pinned or claimed or None
        if name in self.retired:
            return 403, retired_text(name)
        if name and name != "me" and name not in [a["name"] for a in self.agents]:
            self.agents.append({"name": name, "role": None})
        return 0, name

    # ── 편지 놓기 ──
    def deliver(self, sender: str = "research-bot", body: str = "안녕", payload: dict | None = None, to: str = ME) -> dict:
        letter = {
            "id": self.next_id,
            "from_agent": sender,
            "to_agent": to,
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

    def inbox(self, me: str, method: str, path: str, query: dict, body: Any) -> tuple[int, Any]:
        unread = [m for m in self.letters if m["read_at"] is None and m["to_agent"] == me]
        if (method, path) == ("GET", "/mcp/inbox"):
            limit = int(query.get("limit", ["20"])[0])
            return 200, {"messages": unread[:limit], "has_more": len(unread) > limit}
        if (method, path) == ("POST", "/mcp/inbox/read"):
            marked = [m for m in unread if m["id"] <= body["up_to"]]
            for m in marked:
                m["read_at"], m["read_via"] = "2026-12-21T00:01:00+00:00", "pull"
            return 200, {"marked": len(marked)}
        if (method, path) == ("POST", "/mcp/inbox"):
            names = [a["name"] for a in self.agents if a["name"] not in self.retired]
            to = body["to"]
            if to == "me":
                ask = f"{OWNER}께 직접 물어보세요"
                return 404, {"detail": f"'me'({OWNER}) 칸은 없습니다. 사람의 허락·결정이 필요하면 {ask}"}
            if to not in names:
                why = retired_text(to) if to in self.retired else f"'{to}' 에이전트가 없습니다"
                return 404, {"detail": f"{why}. 보낼 수 있는 곳: {', '.join(names)}"}
            self.sent.append(body)
            return 201, {
                "id": 100 + len(self.sent),
                "from_agent": me,
                "to_agent": body["to"],
                "body": body["body"],
                "payload": body["payload"],
            }
        if (method, path) == ("GET", "/mcp/inbox/agents"):
            return 200, {
                "you": me,
                "rules": ["받는 이는 아래 agents의 name 가운데 하나다. 자기 자신에게는 보내지 않는다."],
                "agents": [
                    {
                        **a,
                        "receives": "pull",
                        "reply_speed": "몇 초 안에 (에이전트가 확인하는 주기마다)",
                        "last_seen": None,
                        "is_you": a["name"] == me,
                    }
                    for a in self.agents
                    if a["name"] not in self.retired
                ],
            }
        if (method, path) == ("GET", "/mcp/inbox/release"):
            return 200, dict(self.release)
        if (method, path) == ("PUT", "/mcp/inbox/me"):
            self.profiles[me] = {**self.profiles.get(me, {}), **body}
            return 200, {"agent": me, **self.profiles[me]}
        return 404, {"detail": "Not Found"}
