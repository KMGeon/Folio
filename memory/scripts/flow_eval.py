"""흐름 평가: 지어낸 대화를 원문으로 넣고 추출 → 드림 → 훅과 같은 조건의 검색 → 주입 글까지 돌려,
답에 필요한 값이 끝까지 남는지 센다.

    uv run python scripts/flow_eval.py                    # 대역 모델, 임시 Postgres 컨테이너 (AI 비용 없음, 돌릴 때마다 같은 값)
    uv run python scripts/flow_eval.py --show-misses      # 답이 주입되지 않은 질문과 그때 주입된 글
    uv run python scripts/flow_eval.py --json 결과.json    # 사실·질문마다의 결과까지 파일로
    uv run python scripts/flow_eval.py --every-turns 5    # 한 번 주고받을 때마다 올리고, 5번마다 뽑는다 (대화 중에 뽑는 실제 서버처럼)
    uv run python scripts/flow_eval.py --real             # 환경 변수에 설정된 실제 모델로 (AI 비용이 든다)

사례는 scripts/flow_eval_cases.json 에 있다. 모두 지어낸 자료다. 모양:

    {"kinds": {"detail": "갈래 설명", ...},
     "sessions": [{"id": "shop-1", "repo": "shop", "round": 1, "lines": [
         {"uuid": "pay-2", "role": "assistant", "text": "결제 타임아웃을 47초로 늘렸습니다.",
          "facts": [{"body": "쇼핑몰 결제 타임아웃은 47초다", "needle": "47초", "page": "work/shop-payment", "gist": "결제 타임아웃을 늘렸다"}]}]}],
     "questions": [{"q": "결제 타임아웃이 몇 초지?", "must": ["47초"], "kind": "detail", "repo": "shop"}],
     "unrelated": ["저장된 기억과 무관한 질문", ...]}

- `round`: 같은 차례의 세션을 함께 올리고 추출·드림을 끝낸 뒤 다음 차례로 간다 (뒤 세션이 이미 있는 페이지에 사실을 더하는 상황).
- `facts`: 모델이 그 줄에서 뽑아야 하는 사실. `needle`은 그 사실의 근거 문구, `page`는 드림이 고를 페이지,
  `gist`는 줄여 적는 드림이 페이지에 적을 줄이다 (없으면 `body`를 그대로 적는다).
- 줄의 `repeat` {"line", "times"}: 글의 `{repeat}` 자리에 그 줄을 번호(`{n}`)를 매겨 되풀이해 넣는다 (긴 메시지를 짧게 적으려고).
- `must`: 답하려면 주입 글에 들어 있어야 하는 값. `repo`: 그 질문을 하는 저장소 (훅이 검색에 붙인다).

대역 모델(ScriptedLLM)은 실제 지시문 조립을 거친 요청 글을 보고 답한다. 그 글에 근거 문구가 있는 사실만 노트로 내므로
"줄 뒤쪽이 잘려 모델에 가지 않은 사실"과 "한 줄에서 나온 사실 여러 개"가 실제 코드 경로대로 드러난다.

질문은 세 조건으로 찾는다. 셋 다 훅이 쓰는 SDK 클라이언트와 주입 글 만들기(format_hits)를 그대로 거친다.
- 기본: 훅과 같은 요청 (hooks.TOP_K, hooks.MIN_SCORE)
- 근거까지: 같은 요청에 include_evidence=True (페이지에 들어간 노트도 결과로 받는다. 기본 검색이 닿을 수 있는 위쪽 값)
- 낱말로만: 질문 임베딩 없이, 점수 기준도 없이 위 hooks.TOP_K개. 낱말 검색이 혼자서 무엇을 찾는지 본다
  (검색용 AI가 답하지 않으면 검색은 낱말로만 돈다. 그때의 점수는 훅의 기준과 견줄 수 없는 값이라 기준을 두지 않는다)
지표의 뜻은 아래 METRICS에 있고 출력 표에도 함께 나온다.

--real 은 대역 대신 설정된 모델(ANTHROPIC_API_KEY · VOYAGE_API_KEY 등)을 쓴다. 모델이 쓴 글은 사례의 글과 글자 그대로 같지 않으므로
사실을 근거 문구로 센다: facts_kept 는 needle 이 어떤 노트 본문에 있는가, facts_on_pages 는 needle 이 살아 있는 페이지 본문에 있는가.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import re
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast, get_args

from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import func, select, update

from folio_memory import hooks
from folio_memory.client import MemoryClient
from folio_memory.config import Config
from folio_memory.redaction import redact
from folio_memory.transcripts import MAX_TEXT
from folio_memory_server import config, container
from folio_memory_server.db import migrate
from folio_memory_server.db.models import Episode, Job, Page, RawLine
from folio_memory_server.main import create_app
from folio_memory_server.providers.base import Embedder, NotConfigured, Usage
from folio_memory_server.providers.llm.prompting import PromptLLM
from folio_memory_server.providers.llm.schemas import (
    DreamOutput,
    Extraction,
    LineEdit,
    PageType,
    PageWrite,
    ReviewOutput,
    StandupOutput,
    UsedRef,
)
from folio_memory_server.shared import state
from folio_memory_server.shared.auth import create_key
from folio_memory_server.worker import runner

CASES = Path(__file__).with_name("flow_eval_cases.json")
SCHEMA = "memory"
ACCOUNT = "flow-eval"
PROFILE = "personal"
AGENT = "claude-code"  # 훅이 요청에 붙이는 에이전트 이름
MAX_PASSES = 50  # 예약 → 실행을 되풀이하는 한도. 평소에는 두세 번이면 끝난다
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")

METRICS = {
    "facts_kept": "사례의 사실 중 노트로 저장된 것",
    "facts_on_pages": "노트가 된 사실 중 살아 있는 페이지 본문에 남은 것",
    "answers_injected": "기본 검색의 주입 글에 답이 든 질문",
    "answers_with_evidence": "근거 노트까지 찾았을 때 답이 든 질문",
    "answers_by_keyword": "낱말 검색만으로(질문 임베딩도 점수 기준도 없이) 찾은 글에 답이 든 질문",
    "unrelated_injected": "기억이 하나라도 주입된 무관한 질문 (낮을수록 좋다)",
    "unrelated_hits_avg": "무관한 질문 하나에 주입된 기억 수 (낮을수록 좋다)",
    "injected_chars_avg": "질문 하나에 주입된 글자 수 (참고)",
}
# 검색 조건마다의 지표 → 질문 결과 줄의 칸
ANSWERS = {"answers_injected": "injected", "answers_with_evidence": "with_evidence", "answers_by_keyword": "by_keyword"}
# 비율 지표의 분모 (적혀 있지 않으면 질문 수)
OUT_OF = {"facts_kept": "facts", "facts_on_pages": "facts_kept", "unrelated_injected": "unrelated"}


# ── 사례 ──


@dataclass(frozen=True)
class Fact:
    line: str  # 이 사실이 나온 줄의 uuid
    body: str
    needle: str
    page: str  # "type/slug"
    gist: str


@dataclass(frozen=True)
class Session:
    id: str
    repo: str | None
    round: int
    lines: tuple[dict[str, str], ...]  # 올리는 모양 그대로: uuid, role, text


@dataclass(frozen=True)
class Question:
    q: str
    must: tuple[str, ...]
    kind: str
    repo: str | None


@dataclass(frozen=True)
class Cases:
    kinds: dict[str, str]
    sessions: tuple[Session, ...]
    facts: tuple[Fact, ...]
    questions: tuple[Question, ...]
    unrelated: tuple[str, ...]

    def rounds(self) -> list[list[Session]]:
        return [[s for s in self.sessions if s.round == r] for r in sorted({s.round for s in self.sessions})]


def _line_text(raw: dict[str, Any]) -> str:
    text = raw["text"]
    if rep := raw.get("repeat"):
        text = text.replace("{repeat}", "".join(rep["line"].replace("{n}", str(i + 1)) for i in range(rep["times"])))
    return text.strip()


def parse_cases(data: dict[str, Any]) -> Cases:
    sessions, facts = [], []
    for s in data["sessions"]:
        lines = []
        for raw in s["lines"]:
            lines.append({"uuid": raw["uuid"], "role": raw["role"], "text": _line_text(raw)})
            for f in raw.get("facts", []):
                body = f["body"].strip()
                facts.append(Fact(raw["uuid"], body, f["needle"], f["page"], f.get("gist", body).strip()))
        sessions.append(Session(s["id"], s.get("repo"), s.get("round", 1), tuple(lines)))
    questions = tuple(Question(q["q"], tuple(q["must"]), q["kind"], q.get("repo")) for q in data["questions"])
    cases = Cases(dict(data["kinds"]), tuple(sessions), tuple(facts), questions, tuple(data["unrelated"]))
    if problems := _problems(cases):
        raise ValueError("사례가 맞지 않는다:\n" + "\n".join(f"- {p}" for p in problems))
    return cases


def load_cases(path: Path = CASES) -> Cases:
    return parse_cases(json.loads(path.read_text("utf-8")))


def _twice(values: list[str]) -> list[str]:
    return sorted({v for v in values if values.count(v) > 1})


def _problems(c: Cases) -> list[str]:
    """사례가 재려는 것을 잴 수 있는 모양인지 본다. 틀린 사례는 조용히 틀린 숫자가 된다."""
    out: list[str] = []
    lines = {ln["uuid"]: ln["text"] for s in c.sessions for ln in s.lines}
    out += [f"겹치는 세션 id: {v}" for v in _twice([s.id for s in c.sessions])]
    out += [f"겹치는 줄 uuid: {v}" for v in _twice([ln["uuid"] for s in c.sessions for ln in s.lines])]
    out += [f"겹치는 사실 본문: {v}" for v in _twice([f.body for f in c.facts])]
    out += [f"겹치는 페이지 줄(gist): {v}" for v in _twice([f.gist for f in c.facts])]
    for uuid, text in lines.items():
        if len(text) > MAX_TEXT:
            out.append(f"{uuid}: 줄이 {MAX_TEXT:,}자를 넘는다 (플러그인은 그보다 긴 줄을 잘라 올린다)")
        if redact(text) != text:
            out.append(f"{uuid}: 가리기 규칙에 걸리는 글이다 (저장될 때 바뀐다)")
    for f in c.facts:
        kind, _, slug = f.page.partition("/")
        if kind not in get_args(PageType) or not SLUG_RE.match(slug):
            out.append(f"{f.line}: 페이지 이름이 틀렸다: {f.page}")
        if f.needle not in lines[f.line] or f.needle not in f.body:
            out.append(f"{f.line}: needle '{f.needle}'은 그 줄의 글과 사실 본문에 모두 있어야 한다")
        if [o for o in c.facts if o is not f and f.needle in o.body]:
            out.append(f"{f.line}: needle '{f.needle}'이 다른 사실의 본문에도 있다 (어느 사실이 남았는지 가릴 수 없다)")
    for q in c.questions:
        out += _prompt_problems(q.q)
        if q.kind not in c.kinds:
            out.append(f"'{q.q}': kinds에 없는 갈래 {q.kind}")
        if not q.must:
            out.append(f"'{q.q}': must가 비었다")
        for value in q.must:
            if sum(value in f.body for f in c.facts) != 1 or [f for f in c.facts if value in f.gist and value not in f.body]:
                out.append(f"'{q.q}': must '{value}'은 사실 하나의 본문에만 있어야 한다 (다른 글로 답한 것처럼 세지 않게)")
    for q in c.unrelated:
        out += _prompt_problems(q)
    if not (c.facts and c.questions and c.unrelated):
        out.append("사실, 질문, 무관한 질문이 모두 하나 이상 있어야 한다")
    return out


def _prompt_problems(q: str) -> list[str]:
    """훅이 검색하지 않는 글(짧은 말, 슬래시 명령)이나 가리기에 걸리는 글은 질문으로 쓸 수 없다."""
    if len(q.strip()) < hooks.MIN_PROMPT_CHARS or q.startswith("/") or redact(q) != q:
        return [f"'{q}': 훅이 그대로 검색하는 질문이 아니다"]
    return []


# ── 대역 모델 ──


def page_line(fact: Fact) -> str:
    return f"- {fact.gist}"


class ScriptedLLM(PromptLLM):
    """대본(사례)대로 답하는 대역 모델.

    추출은 실제 지시문 조립(PromptLLM.extract)이 만든 요청 글에서 줄마다 모델에 간 글을 보고, 그 안에 근거 문구가 있는 사실만 낸다.
    드림은 노트 본문으로 사례의 사실을 찾아 그 사실의 페이지에 한 줄을 더한다. 새 페이지는 본문을 쓰고, 있는 페이지는 더할 줄만 낸다.
    본문이 보이지 않은 페이지는 가리키기만 한다 (모델은 보지 못한 글을 고칠 수 없다). 사례에 없는 노트는 보류한다."""

    def __init__(self, cases: Cases):
        super().__init__("scripted-extract", "scripted-dream")
        self._by_line: dict[str, list[Fact]] = {ln["uuid"]: [] for s in cases.sessions for ln in s.lines}
        for f in cases.facts:
            self._by_line[f.line].append(f)
        self._by_body = {f.body: f for f in cases.facts}

    def _parse[T: BaseModel](self, model: str, system: str, user: str, schema: type[T], purpose: str, max_tokens: int) -> tuple[T, Usage]:
        usage = Usage("fake", model, purpose, input_tokens=len(user) // 3)
        if schema is Extraction:
            return schema.model_validate({"notes": self._notes(user)}), usage
        if schema is StandupOutput:  # 평가에 쓰지 않는다
            return schema.model_validate({"yesterday": [], "today": [], "blockers": []}), usage
        if schema is ReviewOutput:  # 대본에는 겹치거나 어긋난 페이지가 없다. 돌아보기는 돌되 고칠 것을 내지 않는다
            return schema.model_validate({"fixes": [], "merges": [], "splits": [], "renames": [], "summary": ""}), usage
        raise NotImplementedError(f"대역 모델은 {purpose} 요청에 답하지 않는다")

    def _notes(self, user: str) -> list[dict]:
        return [
            {"body": f.body, "line_uuids": [uuid]} for uuid, shown in self._shown(user) for f in self._by_line[uuid] if f.needle in shown
        ]

    def _shown(self, user: str) -> list[tuple[str, str]]:
        """요청 글을 줄 머리표 `[uuid] `로 나눠, 줄마다 모델에 실제로 간 글을 순서대로 돌려준다."""
        marks = sorted((at, uuid) for uuid in self._by_line if (at := user.find(f"\n[{uuid}] ")) >= 0)
        ends = [at for at, _ in marks[1:]] + [len(user)]
        return [(uuid, user[at:end]) for (at, uuid), end in zip(marks, ends, strict=True)]

    def dream(
        self,
        profile: str,
        episodes: list[dict],
        pages: list[dict],
        today: str,
        briefs: dict[str, str] | None = None,
        profile_lines: list[dict] | None = None,
    ):
        there = {f"{p['type']}/{p['slug']}": p for p in pages}
        writes: dict[str, PageWrite] = {}
        known: list[UsedRef] = []
        need: list[UsedRef] = []
        held: list[int] = []
        for e in episodes:
            fact = self._by_body.get(e["body"].strip())
            if fact is None:
                held.append(e["id"])
                continue
            kind, _, slug = fact.page.partition("/")
            ref = UsedRef(episode_id=e["id"], type=cast(PageType, kind), slug=slug)
            page, w, line = there.get(fact.page), writes.get(fact.page), page_line(fact)
            if page is not None and not page.get("full"):
                need.append(ref)
                continue
            written = [*(page["current"] if page else "").splitlines(), *((w.current or "") if w else "").splitlines()]
            written += [x.new for x in (w.edits if w else [])]
            if line in written:
                known.append(ref)
                continue
            if w is None:
                w = writes[fact.page] = PageWrite(
                    type=ref.type, slug=slug, title=slug.replace("-", " "), summary="", repo=e.get("repo"), change="", episode_ids=[]
                )
            if page is None:
                w.current = f"{w.current}\n{line}" if w.current else line
            else:
                w.edits.append(LineEdit(op="add", new=line))
            w.summary, w.change = fact.gist[:150], f"추가: {fact.gist[:80]}"
            w.episode_ids.append(e["id"])
        out = DreamOutput(
            writes=list(writes.values()),
            already_known=known,
            need_body=need,
            kept=[],
            held=held,
            cards=[],
            summary=f"페이지 {len(writes)}장",
        )
        return out, Usage("fake", self.dream_model, "dream", input_tokens=sum(len(e["body"]) for e in episodes) // 3)


class QueryEmbeddingDown:
    """질문 임베딩만 받지 못하는 검색용 모델. 검색용 AI가 답하지 않을 때처럼 검색이 낱말로만 돈다."""

    def __init__(self, inner: Embedder):
        self._inner, self.model = inner, inner.model

    def embed(self, texts: list[str], input_type: str) -> tuple[list[list[float]], Usage]:
        if input_type == "query":
            raise NotConfigured("흐름 평가: 질문 임베딩 없이 찾는다")
        return self._inner.embed(texts, input_type)


# ── 실행 ──


class LocalClient(MemoryClient):
    """SDK 클라이언트 그대로, 보내는 곳만 같은 프로세스의 API다. 훅이 보내는 것과 같은 요청(가리기, 빈 칸 빼기)이 같은 입구로 들어간다."""

    def __init__(self, http: TestClient, api_key: str):
        super().__init__(config=Config(url="", api_key=api_key, profile=PROFILE))
        self._http = http

    def request(self, method: str, path: str, body: dict | None = None, query: dict | None = None, timeout: float | None = None) -> Any:
        params = {k: v for k, v in (query or {}).items() if v is not None}
        r = self._http.request(method, path, json=body, params=params, headers={"X-API-Key": self.config.api_key or ""})
        r.raise_for_status()
        return r.json()


@contextmanager
def _served(app: container.App, api_key: str) -> Iterator[LocalClient]:
    """이 묶음으로 도는 API를 같은 프로세스에 띄운다. 끝나면 묶음 보관소를 원래대로 돌려 놓는다."""
    before = dict(state.STATE)
    state.STATE.clear()
    state.STATE.update(app=app, owned=False)
    try:
        with TestClient(create_app()) as http:
            yield LocalClient(http, api_key)
    finally:
        state.STATE.clear()
        state.STATE.update(before)


@contextmanager
def _without_query_vectors(app: container.App, api_key: str) -> Iterator[LocalClient]:
    """질문 임베딩을 받지 못하는 서버. 검색이 질문마다 남기는 "낱말로만 찾는다"는 경고는 일부러 만든 것이라 찍지 않는다."""
    log = logging.getLogger("folio_memory_server.search.service")
    level = log.level
    log.setLevel(logging.ERROR)
    try:
        with _served(dataclasses.replace(app, embedder=QueryEmbeddingDown(app.embedder)), api_key) as client:
            yield client
    finally:
        log.setLevel(level)


def _require_empty(app: container.App) -> None:
    """작업자가 이 DB의 대기 작업을 모두 돌리므로, 다른 기억이 있는 DB에서는 돌지 않는다."""
    with app.db.tx() as s:
        if s.scalar(select(func.count()).select_from(RawLine)) or s.scalar(select(func.count()).select_from(Episode)):
            raise RuntimeError("흐름 평가는 빈 DB에서만 돈다 (이미 원문이나 노트가 있다). 운영 DB에 돌리지 않는다.")


def _work(app: container.App) -> None:
    """추출·드림 작업을 남김없이 돌린다. 끝나지 못한 작업이 있으면 숫자를 믿을 수 없으므로 멈춘다."""
    for _ in range(MAX_PASSES):
        runner.schedule(app)
        done = runner.drain(app)
        if not done:
            return
        if failed := [d for d in done if "result" not in d]:
            raise RuntimeError(f"끝나지 못한 작업이 있다: {failed}")
    raise RuntimeError(f"작업이 {MAX_PASSES}번을 돌아도 끝나지 않는다")


def _turns(lines: tuple[dict[str, str], ...]) -> list[list[dict[str, str]]]:
    """사용자 말마다 나눈다: 플러그인이 답이 끝날 때마다 올리는 단위."""
    out: list[list[dict[str, str]]] = []
    for ln in lines:
        if ln["role"] == "user" or not out:
            out.append([])
        out[-1].append(ln)
    return out


def talk(app: container.App, client: MemoryClient, sess: Session) -> None:
    """대화가 이어지듯 한 번 주고받을 때마다 올리고, 그때그때 걸린 추출만 돌린다. 끝나면 나머지를 뽑게 한다."""
    turns = _turns(sess.lines)
    for i, turn in enumerate(turns, 1):
        client.upload_lines(sess.id, turn, repo=sess.repo, agent=AGENT, flush=i == len(turns))
        if failed := [d for d in runner.drain(app) if "result" not in d]:
            raise RuntimeError(f"끝나지 못한 작업이 있다: {failed}")


def _inject(
    client: MemoryClient, prompt: str, repo: str | None, include_evidence: bool = False, min_score: float | None = None
) -> tuple[int, str]:
    """훅(hooks.on_user_prompt)과 같은 조건으로 찾아 주입 글을 만든다. min_score를 주지 않으면 훅의 기준이다. (주입된 기억 수, 주입 글)"""
    floor = hooks.MIN_SCORE if min_score is None else min_score
    hits = client.recall(prompt, top_k=hooks.TOP_K, repo=repo, agent=AGENT, min_score=floor, include_evidence=include_evidence)
    return len(hits), hooks.format_hits(hits) or ""


def _unrelated_row(client: MemoryClient, q: str) -> dict:
    hits, text = _inject(client, q, None)
    return {"q": q, "hits": hits, "chars": len(text)}


def _stored(app: container.App, account: str) -> tuple[list[str], list[str]]:
    """저장된 노트 본문과 살아 있는 페이지 본문."""
    with app.db.tx() as s:
        notes = list(s.scalars(select(Episode.body).where(Episode.account == account, Episode.kind == "note")))
        pages = list(s.scalars(select(Page.current).where(Page.account == account, Page.status != "merged")))
    return notes, pages


def _fact_rows(cases: Cases, notes: list[str], pages: list[str], by_needle: bool) -> list[dict]:
    page_lines = {ln for p in pages for ln in p.splitlines()}
    rows = []
    for f in cases.facts:
        if by_needle:  # 실제 모델이 쓴 글은 사례와 글자 그대로 같지 않다
            kept, on_page = any(f.needle in n for n in notes), any(f.needle in p for p in pages)
        else:
            kept, on_page = f.body in notes, page_line(f) in page_lines
        rows.append({"line": f.line, "body": f.body, "page": f.page, "kept": kept, "on_page": kept and on_page})
    return rows


def _question_row(q: Question, default: tuple[int, str], wide: tuple[int, str], narrow: tuple[int, str]) -> dict:
    hits, text = default
    return {
        "q": q.q,
        "kind": q.kind,
        "must": list(q.must),
        "injected": all(v in text for v in q.must),
        "with_evidence": all(v in wide[1] for v in q.must),
        "by_keyword": all(v in narrow[1] for v in q.must),
        "hits": hits,
        "chars": len(text),
        "text": text,
    }


def _ratio(hit: int, of: int) -> float:
    return hit / of if of else 0.0


def _summary(facts: list[dict], asked: list[dict], noise: list[dict]) -> tuple[dict, dict, dict]:
    """(센 것, 지표, 갈래별 센 것)"""
    counts = {
        "facts": len(facts),
        "facts_kept": sum(f["kept"] for f in facts),
        "facts_on_pages": sum(f["on_page"] for f in facts),
        "questions": len(asked),
        **{name: sum(q[column] for q in asked) for name, column in ANSWERS.items()},
        "unrelated": len(noise),
        "unrelated_injected": sum(1 for u in noise if u["hits"]),
    }
    metrics = {name: _ratio(counts[name], counts[OUT_OF.get(name, "questions")]) for name in METRICS if name in counts}
    metrics["unrelated_hits_avg"] = _ratio(sum(u["hits"] for u in noise), len(noise))
    metrics["injected_chars_avg"] = _ratio(sum(q["chars"] for q in asked), len(asked))
    by_kind: dict[str, dict[str, int]] = {}
    for q in asked:
        k = by_kind.setdefault(q["kind"], dict.fromkeys(("questions", *ANSWERS), 0))
        k["questions"] += 1
        for name, column in ANSWERS.items():
            k[name] += q[column]
    return counts, metrics, by_kind


def run(app: container.App, cases: Cases, real: bool = False, every_turns: int = 0) -> dict:
    """사례를 끝까지 돌려 지표를 낸다. every_turns를 주면 세션을 통째로 올리지 않고 대화하듯 올리며 그만큼마다 뽑는다.

    real이면 app의 모델을 그대로 쓰고, 아니면 정리용 모델을 대본대로 답하는 대역으로 바꿔 돈다."""
    _require_empty(app)
    waits: dict[str, int] = {"extract_quiet_seconds": 0, "dream_delay_seconds": 0, "dream_notes_delay_seconds": 0}
    if every_turns:  # 조용해져서 뽑는 일과 드림은 대화가 끝난 뒤에만
        waits |= {"extract_every_turns": every_turns, "extract_quiet_seconds": 3600, "dream_notes_delay_seconds": 3600}
    settings = app.settings.model_copy(update=waits)
    app = dataclasses.replace(app, settings=settings, llm=app.llm if real else ScriptedLLM(cases))
    account = settings.default_account
    with app.db.tx() as s:
        _, key = create_key(s, account, "flow-eval")
    with _served(app, key) as client:
        for sessions in cases.rounds():
            for sess in sessions:
                if every_turns:
                    talk(app, client, sess)
                else:
                    client.upload_lines(sess.id, list(sess.lines), repo=sess.repo, agent=AGENT)
            if every_turns:  # 모아 두던 드림을 이제 돌린다
                with app.db.tx() as s:
                    s.execute(update(Job).where(Job.status == "queued").values(run_after=func.now()))
            _work(app)
        default = [_inject(client, q.q, q.repo) for q in cases.questions]
        wide = [_inject(client, q.q, q.repo, include_evidence=True) for q in cases.questions]
        noise = [_unrelated_row(client, q) for q in cases.unrelated]
    with _without_query_vectors(app, key) as client:
        narrow = [_inject(client, q.q, q.repo, min_score=0.0) for q in cases.questions]
    asked = [_question_row(*row) for row in zip(cases.questions, default, wide, narrow, strict=True)]
    notes, pages = _stored(app, account)
    facts = _fact_rows(cases, notes, pages, by_needle=real)
    counts, metrics, by_kind = _summary(facts, asked, noise)
    return {
        "mode": "real" if real else "scripted",
        "condition": {
            "every_turns": every_turns,
            "top_k": hooks.TOP_K,
            "min_score": hooks.MIN_SCORE,
            "extract_model": app.llm.extract_model,
            "dream_model": app.llm.dream_model,
            "embed_model": app.embedder.model,
            "reranker": type(app.reranker).__name__,
        },
        "stored": {
            "sessions": len(cases.sessions),
            "lines": sum(len(s.lines) for s in cases.sessions),
            "notes": len(notes),
            "pages": len(pages),
        },
        "counts": counts,
        "metrics": metrics,
        "by_kind": by_kind,
        "kinds": cases.kinds,
        "facts": facts,
        "questions": asked,
        "unrelated": noise,
    }


# ── 명령줄 ──


def render(r: dict, show_misses: bool = False) -> str:
    c, m, cond, st = r["counts"], r["metrics"], r["condition"], r["stored"]
    out = [
        f"흐름 평가 · {'실제 모델' if r['mode'] == 'real' else '대역 모델'} ({cond['extract_model']} / {cond['dream_model']})"
        f" · 검색 {cond['embed_model']} · 재정렬 {cond['reranker']}",
        f"훅 조건 top_k={cond['top_k']} min_score={cond['min_score']} · 세션 {st['sessions']} · 줄 {st['lines']}"
        f" · 사실 {c['facts']} → 노트 {st['notes']} · 페이지 {st['pages']} · 질문 {c['questions']} · 무관한 질문 {c['unrelated']}",
        "",
        f"{'지표':<22}{'값':>8}{'센 것':>9}  뜻",
    ]
    for name, meaning in METRICS.items():
        if name in c:
            value, counted = f"{m[name]:.1%}", f"{c[name]}/{c[OUT_OF.get(name, 'questions')]}"
        else:
            value, counted = f"{m[name]:.1f}", ""
        out.append(f"{name:<24}{value:>8}{counted:>10}  {meaning}")
    out += ["", f"{'갈래':<10}{'질문':>4}{'기본':>6}{'근거까지':>8}{'낱말로만':>8}  뜻"]
    for kind, k in r["by_kind"].items():
        cells = "".join(f"{k[name]:>{width}}" for name, width in zip(ANSWERS, (8, 12, 12), strict=True))
        out.append(f"{kind:<12}{k['questions']:>6}{cells}  {r['kinds'].get(kind, '')}")
    if show_misses:
        out += ["", "기본 검색으로 답이 주입되지 않은 질문:"]
        for q in r["questions"]:
            if not q["injected"]:
                note = "근거까지 찾으면 있음" if q["with_evidence"] else "근거까지 찾아도 없음"
                out += [f"[{q['kind']}] {q['q']} → {', '.join(q['must'])} ({note})", *(f"    {ln}" for ln in q["text"].splitlines())]
    return "\n".join(out)


def build_app(url: str, real: bool) -> container.App:
    """real이면 모델을 평소처럼 설정(환경 변수)에서 만든다. 아니면 저장소의 가짜 모델 묶음이다 (run이 정리용 모델만 대역으로 바꾼다)."""
    settings = config.Settings(  # type: ignore[call-arg]  # 적지 않은 값은 기본값이나 환경 변수에서
        database_url=url,
        default_account=ACCOUNT,
        db_schema=SCHEMA,
        fake_models=not real,
        extract_quiet_seconds=0,
        dream_delay_seconds=0,
        dream_notes_delay_seconds=0,
    )
    return container.build(settings)


@contextmanager
def temp_database() -> Iterator[str]:
    """한 번 쓰고 버리는 Postgres 컨테이너."""
    from bench import start_postgres  # 같은 폴더의 scripts/bench.py

    url, name = start_postgres()
    try:
        migrate(url, SCHEMA)
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", type=Path, default=CASES, help="사례 파일")
    ap.add_argument("--real", action="store_true", help="대역 대신 설정된 실제 모델로 (AI 비용이 든다)")
    ap.add_argument("--show-misses", action="store_true", help="기본 검색으로 답이 주입되지 않은 질문과 그때 주입된 글")
    ap.add_argument("--json", type=Path, help="사실·질문마다의 결과까지 이 파일로")
    ap.add_argument("--every-turns", type=int, default=0, help="대화하듯 올리며 이만큼 주고받을 때마다 뽑는다 (0: 세션을 통째로 올린다)")
    a = ap.parse_args(argv)
    cases = load_cases(a.cases)
    with temp_database() as url:
        app = build_app(url, a.real)
        try:
            if a.real and not (app.can_think and app.can_embed):
                print(
                    "실제 모델이 설정되지 않았다. 정리용 모델과 검색용 모델의 키를 환경 변수로 준다 (예: ANTHROPIC_API_KEY, VOYAGE_API_KEY)."
                )
                return 2
            report = run(app, cases, real=a.real, every_turns=a.every_turns)
        finally:
            app.close()
    print(render(report, a.show_misses))
    if a.json:
        a.json.write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
