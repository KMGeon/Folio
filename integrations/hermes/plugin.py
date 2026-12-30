"""훅과 도구를 Hermes에 잇는다. 검색·가리기·브리프 모양은 SDK(lib/folio_memory)의 것을 그대로 쓴다.

훅은 실패해도 대화를 막지 않는다: 오류는 SDK 기록 파일(hook.log)에만 남긴다.
"""

from __future__ import annotations

import atexit
import json
import os
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from .lib.folio_memory import hooks
from .lib.folio_memory.client import MemoryClient
from .lib.folio_memory.config import Config, memory_url_of
from .lib.folio_memory.state import log
from .lib.folio_memory.transcripts import clip
from .uploader import Uploader

AGENT = "hermes"
TOOLSET = "folio"
BRIEF_TIMEOUT = 4.0
TOOL_TIMEOUT = 20.0
# 이 컴퓨터에서 주인이 직접 연 대화. 메신저는 다른 사람이 볼 수 있어, 설정(platforms)으로 더할 때만 기억을 쓴다.
LOCAL_SURFACES = frozenset({"cli", "tui", "desktop", "gui", "local", "oneshot"})


def _schema(name: str, description: str, required: list[str], **properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required, "additionalProperties": False},
    }


# 도구 이름 → (Folio 기억 도구, 스키마). Hermes의 memory 도구와 헷갈리지 않게 folio_로 시작한다.
TOOLS: dict[str, tuple[str, dict[str, Any]]] = {
    "folio_search": (
        "memory_search",
        _schema(
            "folio_search",
            "Folio에서 예전 결정·설정·방법을 찾는다. Folio는 사용자의 모든 에이전트가 함께 쓰는 기억이다. "
            "대화에 붙은 folio-memory 기억으로 모자라면 쓴다.",
            ["query"],
            query={"type": "string", "description": "찾을 말"},
            top_k={"type": "integer", "minimum": 1, "maximum": 20, "description": "결과 개수 (처음 값 10)"},
        ),
    ),
    "folio_page": (
        "memory_page",
        _schema(
            "folio_page",
            "Folio 주제 페이지 하나를 통째로 읽는다. 검색 결과의 page가 work/shop이면 type은 work, slug는 shop이다.",
            ["type", "slug"],
            type={"type": "string", "enum": ["work", "entity", "playbook", "reference"]},
            slug={"type": "string"},
        ),
    ),
    "folio_remember": (
        "memory_remember",
        _schema(
            "folio_remember",
            "사용자가 기억하라고 했거나 예전 기억이 틀렸다고 바로잡을 때, 사실 하나를 Folio에 남긴다. 다른 에이전트도 읽는다.",
            ["text"],
            text={"type": "string", "description": "그 자체로 뜻이 통하는 한 문장. 비밀값은 넣지 않는다."},
        ),
    ),
}


def _text(message: Any) -> str:
    """Hermes의 말 한마디 → 글. 그림이 섞인 말은 조각 목록으로 온다."""
    if isinstance(message, str):
        return message
    if isinstance(message, list):
        return "\n\n".join(str(p.get("text") or "") for p in message if isinstance(p, dict) and p.get("type") in ("text", "input_text"))
    return ""


def _is_notification(history: Any) -> bool:
    """이 차례를 연 말이 Hermes가 스스로 넣은 알림(예약 작업의 보고, 하위 작업의 결과)인가. Hermes가 그 줄에 적어 둔 표시를 읽는다."""
    asked = next((m for m in reversed(history or []) if isinstance(m, dict) and m.get("role") == "user"), {})
    return asked.get("display_kind") == "internal_notification"


def _is_kanban_worker(ctx: Any) -> bool:
    """칸반 작업자인가. 그 대화의 지시는 배정기가 쓴 것이다.

    Hermes에 묻는다. 플러그인을 따로 띄우는 설정(plugins.isolation: host)에서는 환경 변수가 오지 않는다. 물을 길이 없는 옛 판만 환경 변수를 본다."""
    ask = getattr(getattr(ctx, "sessions", None), "kanban_task", None)
    return bool(ask() if ask else os.environ.get("HERMES_KANBAN_TASK", "").strip())


class FolioPlugin:
    def __init__(self, ctx: Any, uploader: Uploader | None = None):
        self.ctx = ctx
        self.uploader = uploader or Uploader()
        self._uploaded: set[str] = set()  # 이 프로세스가 올린 세션. 끝날 때 남은 노트를 뽑으라고 알린다

    def register(self) -> None:
        ctx = self.ctx
        ctx.register_system_prompt_section("folio-memory.brief", self._guard(self.brief, ""))
        ctx.register_hook("pre_llm_call", self._guard(self.recall))
        ctx.register_hook("post_llm_call", self._guard(self.upload))
        ctx.register_hook("on_session_finalize", self._guard(self.finish))
        ctx.register_hook("on_session_reset", self._guard(self.finish))
        for name, (remote, schema) in TOOLS.items():
            ctx.register_tool(
                name,
                TOOLSET,
                schema,
                self._tool(remote),
                check_fn=lambda: self.client() is not None,
                description=schema["description"],
                default_platforms=sorted(LOCAL_SURFACES),
            )
        ctx.on_unload(self.uploader.drain)
        atexit.register(self.uploader.drain)  # 한 번 묻고 끝나는 실행(hermes -z)도 마지막 말을 올리고 끝난다

    # ── 설정 ──
    def client(self) -> MemoryClient | None:
        """이 프로필의 주소와 토큰, 에이전트 이름. 다른 플러그인의 로그인 파일은 읽지 않는다: 그 에이전트 이름으로 저장되기 때문이다."""
        base = (self.ctx.declared_secret("FOLIO_BASE_URL") or "").strip().rstrip("/")
        token = (self.ctx.declared_secret("FOLIO_INBOX_TOKEN") or "").strip()
        if not token or not base.startswith(("https://", "http://")):
            return None
        agent = (self.ctx.declared_secret("FOLIO_AGENT") or "").strip() or None
        return MemoryClient(config=Config(url=memory_url_of(base), api_key=token, server_url=base, agent=agent, tool=AGENT))

    def allowed(self, surface: str) -> bool:
        extra = str(self.ctx.get_config("platforms", "") or "")
        return surface in LOCAL_SURFACES | {p.strip() for p in extra.split(",") if p.strip()}

    def _mine(self, surface: str) -> bool:
        """주인과 나누는 본 대화인가. 하위 에이전트와 뒤에서 도는 갈래는 뺀다."""
        return self.allowed(surface) and not self.ctx.in_delegated_child() and not self.ctx.fork_origin()

    def _guard(self, fn: Callable[..., Any], fallback: Any = None) -> Callable[..., Any]:
        def run(*args: Any, **kwargs: Any) -> Any:
            try:
                return fn(*args, **kwargs)
            except Exception as e:  # noqa: BLE001 - 훅은 실패해도 에이전트를 막지 않는다
                log(f"{AGENT} {fn.__name__} failed: {type(e).__name__}: {e}")
                return fallback

        return run

    # ── 훅 ──
    def brief(self, info: Mapping[str, Any]) -> str:
        """세션 시스템 안내문에 한 번 들어간다. 대화를 압축해도 남는다."""
        client = self.client()
        if client is None or not self._mine(str(info.get("platform") or self.ctx.session_surface())):
            return ""
        data = client.request("GET", "/api/memory/brief", timeout=BRIEF_TIMEOUT)
        return hooks.format_brief(data, AGENT) or ""

    def recall(self, user_message: Any = None, session_id: str = "", platform: str = "", **_: Any) -> dict[str, str] | None:
        client = self.client()
        if client is None or not self._mine(platform):
            return None
        inp = {
            "session_id": session_id,
            "cwd": self.ctx.session_cwd(),
            "prompt": _text(user_message),
            "subagent": False,
            "first_invocation": True,
        }
        context = hooks.on_user_prompt(client, AGENT, inp)
        return {"context": context} if context else None

    def upload(
        self,
        user_message: Any = None,
        assistant_response: Any = None,
        session_id: str = "",
        turn_id: str = "",
        platform: str = "",
        side_question_token: Any = None,
        conversation_history: Any = None,
        **_: Any,
    ) -> None:
        client, cwd = self.client(), self.ctx.session_cwd()
        if client is None or not session_id or not turn_id or side_question_token or not self._mine(platform) or hooks.private(cwd):
            return
        now = datetime.now(UTC).isoformat()
        # 알림이나 칸반 지시로 시작한 차례는 사용자가 한 말이 아니다. 답만 올린다
        automated = self.ctx.turn_origin() or _is_notification(conversation_history) or _is_kanban_worker(self.ctx)
        asked = "" if automated else _text(user_message)
        said = (("user", asked), ("assistant", _text(assistant_response)))
        # 같은 차례는 늘 같은 uuid라 다시 올려도 서버가 한 번만 저장한다
        lines = [
            {"uuid": f"hermes:{session_id}:{turn_id}:{role}", "role": role, "text": clip(text), "ts": now}
            for role, text in said
            if text.strip()
        ]
        if lines:
            self._uploaded.add(session_id)
            self.uploader.put(client, session_id, lines, repo=hooks.repo_of(cwd))

    def finish(self, session_id: str = "", **_: Any) -> None:
        client = self.client()
        if client is None or session_id not in self._uploaded:
            return
        self._uploaded.discard(session_id)
        self.uploader.put(client, session_id, [], flush=True)

    # ── 도구 ──
    def _tool(self, remote: str) -> Callable[..., str]:
        def call(args: dict[str, Any], **_: Any) -> str:
            surface = self.ctx.session_surface()
            if surface and not self.allowed(surface):
                return json.dumps({"error": "이 대화에서는 Folio 기억을 쓰지 않게 되어 있습니다."}, ensure_ascii=False)
            client = self.client()
            if client is None:
                return json.dumps(
                    {"error": f"{self.ctx.secret_location()}에 FOLIO_BASE_URL과 FOLIO_INBOX_TOKEN을 넣어 주세요."}, ensure_ascii=False
                )
            message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": remote, "arguments": args}}
            try:
                answer = client.request("POST", "/mcp", message, timeout=TOOL_TIMEOUT) or {}
            except Exception as e:  # noqa: BLE001 - 모델이 읽고 다음 일을 정하게 글로 돌려준다
                return json.dumps({"error": str(e)}, ensure_ascii=False)
            if "error" in answer:
                return json.dumps({"error": answer["error"].get("message", "알 수 없는 오류")}, ensure_ascii=False)
            result = answer.get("result") or {}
            text = "\n".join(str(c.get("text") or "") for c in result.get("content") or [] if c.get("type") == "text")
            return json.dumps({"error": text}, ensure_ascii=False) if result.get("isError") else text

        return call
