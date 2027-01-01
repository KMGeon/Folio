"""에이전트 훅 하나로 네 에이전트를 받는다: Claude Code · Codex · Antigravity · Kimi.

    folio-memory hook <event> --agent claude-code|codex|antigravity|kimi   (stdin: 에이전트가 주는 JSON)

이벤트
- session-start : 브리프(공용 칸 '나 프로필' + 이 에이전트 칸)을 이 AI가 스스로 읽는 파일에 쓴다 (brief_file.py).
                  파일로 들어가면 대화에는 넣지 않는다. 그런 파일이 없는 Codex에는 대화에 넣는다.
                  서버가 답하지 않으면 마지막으로 받은 글이 남는다. Kimi는 이 이벤트만 쓴다.
                  우편함의 원하는 판과 맞추고 내 판 보고 (release.py)
- user-prompt   : 사람이 친 말로 검색해 관련 기억 주입. 기준 점수(0.7) 이상인 기억을 3개까지, 기억 하나는 800자까지 넣는다
                  (짧은 말·슬래시 명령·작업 알림·다른 세션의 메시지는 건너뜀, 세션 안에서 이미 넣은 같은 판의 기억은 다시 안 넣음).
                  800자를 넘는 페이지 기억은 제목·요약과 근거 노트를 남기고 날짜가 새 줄부터 담는다
- stop          : 대화 기록 파일에서 새 줄만 서버로 올림 (노트는 서버가 5번 주고받을 때마다, 또는 5분 조용해진 뒤 뽑는다).
                  세션이 끝나거나 대화를 압축할 때 불리면 남은 것을 바로 뽑으라고 알린다
- unstick       : (Claude Code·Codex, Stop) 막혀서 사람에게 물으며 멈추려 하면 전에 어떻게 풀었는지 찾아 이어 가게 한다 — unstick.py
- inbox-watch   : (Claude Code, asyncRewake) 새 편지가 오면 쉬는 대화를 깨운다 — inbox_watch.py

session-start·user-prompt 때 우편함도 본다 (server_url이 있을 때만, 검색과 함께 돈다).
- Claude Code·Codex: 안 읽은 편지가 있으면 세션 시작·질문마다 응답 JSON의 systemMessage로 사용자 화면에 한 줄 (대화에는 안 넣음).
- Antigravity: 화면 줄이 없어 안 읽은 수가 늘었을 때만 대화에 한 줄 넣는다.

훅은 절대 에이전트를 막지 않는다: 어떤 오류도 기록 파일에만 남기고 종료 코드 0.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

from . import brief_file, inbox_watch, release, unstick
from .client import FolioMemoryError, Hit, MemoryClient
from .inbox import InboxClient, Unread, unread_status
from .redaction import redact
from .state import log, safe_name, state_dir
from .transcripts import PARSERS

__all__ = ["AGENTS", "log", "main", "run", "state_dir"]

AGENTS = ("claude-code", "codex", "antigravity", "kimi")
UNSTICK_AGENTS = ("claude-code", "codex")  # Stop 훅이 decision: block 을 받는 에이전트
MIN_PROMPT_CHARS = 10
# 대화에 넣는 양. 사람이 판정한 대화 240건에 다시 흘려 보고 정했다: 0.5·5개일 때는 기억이 필요 없는 말의 91%에도 기억이 들어갔다.
# 0.7·3개로는 그 비율이 41%로 줄고, 기억이 꼭 필요한 말의 91%에는 그대로 들어간다.
MIN_SCORE = float(os.environ.get("FOLIO_MEMORY_MIN_SCORE", "0.7"))  # 서버가 이 점수 아래인 기억을 뺀다
TOP_K = int(os.environ.get("FOLIO_MEMORY_TOP_K", "3"))  # 말 하나에 넣는 기억 수
MAX_CHARS = int(os.environ.get("FOLIO_MEMORY_MAX_CHARS", "800"))  # 기억 하나의 글자 수 (근거 노트 포함)
CUT_MARK = "… (길어서 여기서 자름)"
ROWS_CUT_MARK = "… (길어서 {n}줄 뺌, 새 줄부터 남김)"
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_INJECTED = 500
RECALL_TIMEOUT = float(os.environ.get("FOLIO_MEMORY_HOOK_TIMEOUT", "4"))
BRIEF_TIMEOUT = 4.0  # 세션 시작 훅 한도(5초)보다 먼저 포기해야 마지막 글이라도 넣는다


# ── 입력 모양 맞추기 ──
def normalize(agent: str, payload: dict) -> dict:
    """에이전트마다 다른 입력을 하나로: session_id, cwd, prompt, transcript_path, subagent, first_invocation."""
    if agent == "antigravity":
        ws = payload.get("workspacePaths") or []
        conv = str(payload.get("conversationId") or "")
        root = str(payload.get("rootConversationId") or conv)
        return {
            "session_id": conv,
            "cwd": payload.get("cwd") or (ws[0] if ws else ""),
            "prompt": payload.get("lastUserInput") or "",
            "transcript_path": payload.get("transcriptPath") or "",
            "subagent": bool(root and root != conv),
            "first_invocation": not payload.get("invocationNum"),
            "source": "",
            "ending": False,
        }
    return {
        "session_id": str(payload.get("session_id") or ""),
        "cwd": payload.get("cwd") or "",
        "prompt": payload.get("prompt") or "",
        "transcript_path": payload.get("transcript_path") or "",
        "subagent": bool(payload.get("agent_id")),
        "first_invocation": True,
        "source": str(payload.get("source") or ""),
        "ending": payload.get("hook_event_name") in FLUSH_EVENTS,
    }


def emit(agent: str, event: str, context: str | None, unread: Unread | None = None, inp: dict | None = None) -> dict:
    """context는 대화(모델)에, 안 읽은 편지는 Claude Code·Codex에선 사용자 화면(systemMessage)에만 보인다."""
    if agent == "antigravity":  # 화면 줄이 없어, 안 읽은 수가 늘었을 때만 대화에 한 줄 붙인다
        if event == "user-prompt" and unread is not None and inp is not None:
            notice = _safe(agent, "inbox-notice", inbox_watch.prompt_notice, agent, inp, unread)
            context = "\n\n".join(x for x in (context, notice) if x) or None
        return {"injectSteps": [{"systemMessage": {"systemMessage": context}}]} if context else {}
    out: dict = {}
    if context:
        name = {"session-start": "SessionStart", "user-prompt": "UserPromptSubmit"}[event]
        out["hookSpecificOutput"] = {"hookEventName": name, "additionalContext": context}
    status = unread_status(unread) if unread else None
    if status:
        out["systemMessage"] = status
    return out


GIT_SECONDS = 1.0  # 훅은 대화를 기다리게 하면 안 된다. git이 이 안에 답하지 않으면 폴더 이름을 쓴다


def repo_of(cwd: str) -> str | None:
    """이 폴더가 속한 저장소의 이름. git 워크트리 안이면 작업 폴더가 아니라 원래 저장소의 이름이다.

    워크트리 폴더의 이름을 저장소 이름으로 올리면 같은 저장소의 기억이 폴더마다 다른 프로젝트로 갈린다."""
    if not cwd:
        return None
    try:
        # 이 폴더의 저장소를 묻는다. 물려받은 GIT_DIR 같은 값이 있으면 git은 그 저장소로 답하므로 빼고 부른다
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        out = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--git-common-dir", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=GIT_SECONDS,
            env=env,
        )
        if out.returncode == 0:
            common, top = out.stdout.splitlines()[:2]
            return _repo_name(Path(cwd, common).resolve(), Path(top)) or None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return Path(cwd).name or None


def _repo_name(common: Path, top: Path) -> str:
    """common: 워크트리들이 함께 쓰는 git 폴더, top: 지금 작업 폴더의 뿌리."""
    if common.name == ".git":  # 흔한 모양: <저장소>/.git. 워크트리에서도 원래 저장소의 것을 가리킨다
        return common.parent.name
    if common.suffix == ".git":  # 작업 폴더 없는 저장소(<이름>.git)에 워크트리를 단 모양
        return common.stem
    return top.name  # 서브모듈처럼 git 폴더가 다른 곳에 있으면 작업 폴더의 이름


# ── 세션별 상태 (읽은 위치, 이미 넣은 기억) ──
def _state_file(agent: str, session_id: str) -> Path:
    d = state_dir() / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{agent}-{safe_name(session_id)}.json"


def load_state(agent: str, session_id: str) -> dict:
    try:
        data = json.loads(_state_file(agent, session_id).read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(agent: str, session_id: str, st: dict) -> None:
    f = _state_file(agent, session_id)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(st))
    tmp.replace(f)


# ── 동작 ──
def format_brief(b: dict, agent: str = "") -> str | None:
    return _wrap_brief(brief_file.body(b, agent))


def _wrap_brief(text: str) -> str | None:
    return f"<folio-memory-brief>\n{text}\n</folio-memory-brief>" if text else None


def _today() -> date:
    return date.today()


def _days_ago(days: int | None) -> str:
    if days is None:
        return ""
    return "오늘" if days == 0 else f"{days}일 전"


def _newest(text: str, today: date) -> date | None:
    """글에 적힌 날짜(YYYY-MM-DD) 가운데 가장 새것. 달력에 없는 날짜와 오늘보다 뒤인 날짜(예정일)는 세지 않는다."""
    found = []
    for raw in _ISO_DATE.findall(text):
        with contextlib.suppress(ValueError):
            found.append(date.fromisoformat(raw))
    return max((d for d in found if d <= today), default=None)


def format_hits(hits: list[Hit]) -> str | None:
    if not hits:
        return None
    today = _today()
    lines = ["<folio-memory>", "관련 기억 (folio-memory 검색, 바뀌었을 수 있으니 날짜를 보고 판단):"]
    lines += [_memory(h, today) for h in hits]
    lines.append("</folio-memory>")
    return "\n".join(lines)


def _memory(h: Hit, today: date) -> str:
    """대화에 넣는 기억 하나. MAX_CHARS 글자를 넘지 않는다.

    페이지 기억의 글은 '제목·요약, 빈 줄, 줄들'이고 바뀔 수 있는 줄에는 그 사실의 날짜가 적혀 있다. 머리의 날짜는 그 줄들 가운데 가장 새 날짜다:
    서버가 주는 날짜는 페이지를 마지막으로 고친 날이라, 옛 줄만 꺼낸 기억도 방금 것처럼 보인다. 줄에 날짜가 없으면 서버의 날짜를 쓴다.
    """
    text = h.text.strip()
    lead, _, body = text.partition("\n\n" if "\n\n" in text else "\n")
    rows = [r for r in body.split("\n") if r.strip()]
    newest = _newest("\n".join(rows), today) if h.source_type == "page" else None
    age = _days_ago((today - newest).days if newest else h.age_days)
    head = f"- [{' · '.join(x for x in (h.source, age, h.repo) if x)}] "
    block = "\n".join([head + text, *h.evidence_lines()])
    if len(block) <= MAX_CHARS:
        return block
    fitted = _newest_rows(head + lead, rows, h.evidence_lines(), today) if h.source_type == "page" else None
    return fitted or _clip(block)


def _newest_rows(head: str, rows: list[str], evidence: list[str], today: date) -> str | None:
    """넘치는 페이지 기억: 제목·요약, 질문에 가장 잘 맞은 근거 노트, 날짜가 새 줄, 나머지 근거 노트의 차례로 자리가 되는 만큼 담는다.

    페이지의 줄은 오래된 것부터 쌓여서, 앞에서부터 자르면 새 줄과 맨 뒤의 근거 노트가 빠진다. 실제로 넣었던 기억 1,184개로 쟀다:
    앞에서부터 자르면 가장 새 날짜가 74%에서 보이고 대답에 쓰인 이름이 64% 남는다. 이 차례로는 98%와 72%다 (근거 노트 둘을 먼저 담으면 68%).
    담은 줄은 페이지에 적힌 순서대로 적는다. 소제목은 줄을 골라 담으면 뜻이 없어 뺀다. 제목·요약만으로 넘쳐 아무것도 담지 못하면 None.
    """
    room = MAX_CHARS - len(head) - len(ROWS_CUT_MARK.format(n=len(rows) + len(evidence))) - 2  # 2: 머리 뒤의 빈 줄, 꼬리표 앞의 줄바꿈
    # 날짜가 같은 줄과 날짜가 없는 줄은 페이지 순서를 따른다 (sorted는 같은 값의 순서를 바꾸지 않는다)
    newest_first = sorted(range(len(rows)), key=lambda i: _newest(rows[i], today) or date.min, reverse=True)
    # 담을 차례: (본문 줄인가, 몇 번째인가)
    turns = [(False, i) for i in range(len(evidence))[:1]]
    turns += [(True, i) for i in newest_first if not rows[i].startswith("#")]
    turns += [(False, i) for i in range(len(evidence))[1:]]
    row_ids: set[int] = set()
    note_ids: set[int] = set()
    for is_row, i in turns:
        line = rows[i] if is_row else evidence[i]
        if len(line) + 1 <= room:
            (row_ids if is_row else note_ids).add(i)
            room -= len(line) + 1
    shown = [rows[i] for i in sorted(row_ids)]
    notes = [evidence[i] for i in sorted(note_ids)]
    if not shown and not notes:
        return None
    gone = len(rows) + len(evidence) - len(shown) - len(notes)
    return "\n".join([head, *([""] if shown else []), *shown, *notes, ROWS_CUT_MARK.format(n=gone)])


def _clip(block: str) -> str:
    """기억 하나를 앞에서부터 남기고 줄 끝에서 끊는다 (줄 하나가 아주 길면 글자에서 끊는다). 노트와, 줄을 골라 담지 못한 페이지 기억에 쓴다."""
    room = max(MAX_CHARS - len(CUT_MARK) - 1, 0)
    cut = block.rfind("\n", 0, room + 1)
    head = block[:cut] if cut >= room // 2 else block[:room]
    return f"{head.rstrip()}\n{CUT_MARK}"


FLUSH_EVENTS = ("SessionEnd", "PreCompact")  # stop을 부른 훅이 이것이면 이 세션의 나머지를 바로 뽑게 한다
RESET_SOURCES = ("clear", "compact")  # 대화가 비워지는 SessionStart source
# 우편함도 같이 보는 훅. Antigravity는 세션 시작 때 보여 줄 곳이 없어 질문 때만 본다.
INBOX_EVENTS = {
    "claude-code": ("session-start", "user-prompt"),
    "codex": ("session-start", "user-prompt"),
    "antigravity": ("user-prompt",),
    "kimi": (),
}
# 세션 시작 훅 한도는 5초라 우편함은 짧게 본다 (느려도 브리프를 잃지 않게).
INBOX_TIMEOUT = {"session-start": 2.0, "user-prompt": RECALL_TIMEOUT}


def brief_for(client: MemoryClient, agent: str) -> dict:
    """이 세션이 받을 브리프. 칸은 server가 정한 에이전트(설정에서 밝힌 이름 또는 토큰에 고정된 이름)의 것이다.

    에이전트가 정해지지 않으면 플러그인 이름(claude-code 등) 칸을 읽기만 한다 (`borrowed`)."""
    data = client.brief()
    if isinstance(data, dict) and "shared" in data and not data.get("agent"):
        data = client.brief(agent=agent)
        if isinstance(data, dict):
            data = {**data, "borrowed": True}
    return data


def on_session_start(client: MemoryClient, agent: str, inp: dict) -> str | None:
    if inp["session_id"] and inp["source"] in RESET_SOURCES:
        inbox_watch.reset_told(agent, inp["session_id"])
    try:
        data = brief_for(client, agent)
        context = format_brief(data, agent)
    except (FolioMemoryError, OSError, ValueError) as e:  # 파일은 그대로 두고, 파일이 없는 에이전트에는 마지막 글을 넣는다
        log(f"{agent} brief: {type(e).__name__}: {e}")
        return None if brief_file.in_place(agent) else _once(agent, inp, _wrap_brief(brief_file.last(agent, client.config.agent)))
    try:
        file, _ = brief_file.deliver(agent, data, client.config.agent)
        if file:  # 에이전트가 스스로 읽는다 → 같은 글을 두 번 넣지 않는다
            return None
    except (OSError, ValueError) as e:
        log(f"{agent} brief file: {type(e).__name__}: {e}")
        if brief_file.in_place(agent):
            return None
    return _once(agent, inp, context)


def _once(agent: str, inp: dict, context: str | None) -> str | None:
    """이어서 여는 대화에는 앞서 넣은 글이 남아 있다. 달라졌을 때만 다시 넣는다."""
    if not context or not inp["session_id"]:
        return context
    st, mark = load_state(agent, inp["session_id"]), hashlib.sha256(context.encode()).hexdigest()[:16]
    if inp["source"] == "resume" and st.get("brief") == mark:
        return None
    with contextlib.suppress(OSError):  # 적어 두지 못하면 이어서 열 때 한 번 더 넣을 뿐이다
        save_state(agent, inp["session_id"], {**st, "brief": mark})
    return context


def _digest(*parts: str | None) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update((p or "").encode())
        h.update(b"\0")
    return h.hexdigest()[:16]


def _hit_keys(h: Hit) -> list[str]:
    """같은 기억(page:<id>)이라도 드림이 고치거나 새 근거 노트가 붙으면 다시 넣도록 날짜·내용 지문을 만든다."""
    keys = [f"{h.id}#{_digest(h.date, h.text.strip())}"]
    for e in h.evidence:
        if isinstance(e, dict):
            ev_text = " ".join(str(e.get("text") or "").split())
            keys.append(f"{h.id}#ev:{_digest(str(e.get('id') or ''), str(e.get('date') or ''), ev_text)}")
    return keys


def _injected_history(st: dict) -> list[str]:
    raw = st.get("injected", [])
    if not isinstance(raw, list):
        return []
    return list(dict.fromkeys(x for x in raw if isinstance(x, str)))


# 하네스가 사용자 말 자리에 넣는 글: 작업이 끝났다는 알림, 다른 세션이 보낸 메시지.
# 훅 입력에는 사람이 친 말인지 알려 주는 칸이 없어, 글이 이 꼬리표로 시작하는지로 알아본다.
MACHINE_TAGS = ("task-notification", "cross-session-message", "teammate-message", "agent-message", "relay")
PEER_LEAD = "Another Claude session sent a message:"  # 다른 세션의 메시지 앞에 하네스가 붙이는 줄
_OPENING_TAG = re.compile(r"<([A-Za-z][\w-]*)[\s>]")


def machine_made(prompt: str) -> bool:
    """사람이 친 말이 아니라 작업 알림이나 다른 세션의 메시지인가. 이런 글로는 기억을 찾지 않는다."""
    text = prompt.strip().removeprefix(PEER_LEAD).lstrip()
    tag = _OPENING_TAG.match(text)
    return bool(tag and tag.group(1) in MACHINE_TAGS)


def on_user_prompt(client: MemoryClient, agent: str, inp: dict) -> str | None:
    prompt = (inp["prompt"] or "").strip()
    if inp["subagent"] or not inp["first_invocation"] or len(prompt) < MIN_PROMPT_CHARS or prompt.startswith("/"):
        return None
    if machine_made(prompt):
        return None
    if private(inp["cwd"]):  # 질문도 검색하러 나가지 않는다
        return None
    st = load_state(agent, inp["session_id"])
    history = _injected_history(st)
    seen = set(history)
    hits = client.recall(
        redact(prompt[:8000])[:4000],  # 넉넉히 자른 글을 가린 뒤 자른다: 자른 자리에 걸린 키는 모양이 깨져 못 알아본다
        top_k=TOP_K,
        repo=repo_of(inp["cwd"]),
        agent=agent,
        min_score=MIN_SCORE,
        session_id=inp["session_id"] or None,
        timeout=RECALL_TIMEOUT,
    )[:TOP_K]
    fresh: list[Hit] = []
    added: list[str] = []
    for h in hits:
        keys = _hit_keys(h)
        if any(k not in seen for k in keys):
            fresh.append(h)
            for k in keys:
                if k not in seen:
                    seen.add(k)
                    added.append(k)
    if fresh and inp["session_id"]:
        # 옛 세션 상태에 남은 맨 id("page:1")는 지문 키로 갈아 끼워 한도(500개) 자리를 낭비하지 않는다.
        fresh_ids = {h.id for h in fresh}
        st["injected"] = [*(x for x in history if x not in fresh_ids), *added][-MAX_INJECTED:]
        save_state(agent, inp["session_id"], st)
    return format_hits(fresh)


def private(cwd: str) -> bool:
    """기억과 이어 주지 않을 폴더 (FOLIO_MEMORY_SKIP_DIRS). 그 아래 폴더도 같다."""
    dirs = tuple(p.strip() for p in os.environ.get("FOLIO_MEMORY_SKIP_DIRS", "").split(os.pathsep) if p.strip())
    return inbox_watch.skipped_dir(cwd, dirs)


def on_stop(client: MemoryClient, agent: str, inp: dict) -> str | None:
    path, sid = inp["transcript_path"], inp["session_id"]
    if inp["subagent"] or not path or not sid:
        return None
    st = load_state(agent, sid)
    offset = st.get("offset", 0) if st.get("path") == path else 0
    lines, end = PARSERS[agent](path, offset)
    flush = bool(inp.get("ending"))
    if private(inp["cwd"]):  # 올리지 않되 자리는 옮긴다: 나중에 다른 폴더로 옮겨도 여기서 한 말은 올라가지 않는다
        lines, flush = [], False
    if lines or flush:
        r = client.upload_lines(sid, lines, repo=repo_of(inp["cwd"]), agent=agent, flush=flush)
        log(f"{agent} {sid}: uploaded {r['inserted']} new / {r['duplicates']} dup")
    st.update({"path": path, "offset": end})
    save_state(agent, sid, st)
    return None


HANDLERS = {"session-start": on_session_start, "user-prompt": on_user_prompt, "stop": on_stop}


def _safe(agent: str, event: str, fn: Callable[..., Any], *args: Any) -> Any:
    try:
        return fn(*args)
    except Exception as e:  # noqa: BLE001 - 훅은 실패해도 에이전트를 막지 않는다
        log(f"{agent} {event} failed: {type(e).__name__}: {e}")
        return None


def run(event: str, agent: str, stdin_text: str, client: MemoryClient | None = None, inbox: InboxClient | None = None) -> dict:
    if agent not in AGENTS:
        raise ValueError(f"agent must be one of {AGENTS}")
    if event == "pre-invocation":  # Antigravity는 프롬프트 훅 이름이 다르다
        event = "user-prompt"
    try:
        payload = json.loads(stdin_text or "{}")
    except ValueError:
        payload = {}
    payload = payload if isinstance(payload, dict) else {}
    inp = normalize(agent, payload)
    client = client or MemoryClient(timeout=BRIEF_TIMEOUT if event == "session-start" else None, tool=agent)
    if not client.config.configured:
        log("not configured: run 'folio-memory login' or set FOLIO_MEMORY_API_KEY")
        return {}
    if event == "unstick":  # 멈추지 말라는 답을 모르는 에이전트는 쓰지 않는다
        if agent not in UNSTICK_AGENTS or private(inp["cwd"]):
            return {}
        return _safe(agent, event, unstick.decide, client, agent, payload, repo_of(inp["cwd"])) or {}
    if event not in HANDLERS:
        log(f"{agent}: unknown hook event {event!r}")
        return {}
    inbox = inbox or InboxClient(client.config)
    unread: Unread | None = None
    # 우편함 확인과 판 맞추기(세션 시작 때)는 검색과 같이 돌린다 (훅 시간 한도 안에서 하나가 다른 하나를 기다리지 않게).
    with ThreadPoolExecutor(max_workers=2) as pool:
        notice = (
            pool.submit(_safe, agent, "inbox-notice", inbox_watch.prompt_unread, inbox, inp, INBOX_TIMEOUT[event])
            if event in INBOX_EVENTS[agent] and inbox.configured
            else None
        )
        synced = pool.submit(_safe, agent, "release", release.tick, inbox, agent) if event == "session-start" and inbox.configured else None
        context = _safe(agent, event, HANDLERS[event], client, agent, inp)
        unread = notice.result() if notice else None
        if synced:
            synced.result()
    return {} if event == "stop" else emit(agent, event, context, unread, inp)


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    event = argv[0] if argv else ""
    agent = argv[argv.index("--agent") + 1] if "--agent" in argv else "claude-code"
    if event == "inbox-watch":
        code, message = inbox_watch.run_hook(agent, sys.stdin.read())
        if code == 2:
            sys.stderr.write(message + "\n")
            sys.stderr.flush()
        return code
    out = run(event, agent, sys.stdin.read())
    if out:
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
    return 0
