"""추출·드림·스탠드업 요청 글. 어느 회사 모델이든 같은 지시문과 같은 답 모양을 쓴다 (회사별 파일은 보내는 법만 안다)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Collection, Sequence
from typing import Any

import anthropic
from pydantic import BaseModel

from ..base import Usage
from .prompts import (
    ANSWER_SYSTEM,
    DREAM_SYSTEM,
    EXTRACT_SYSTEM,
    REVIEW_SYSTEM,
    SEED_SYSTEM,
    STANDUP_SYSTEM,
    SUGGEST_SYSTEM,
    in_language,
)
from .schemas import (
    PROFILE_LIMIT,
    AnswerOutput,
    DreamOutput,
    Extraction,
    ProfileSeed,
    QuestionsOutput,
    ReviewOutput,
    StandupOutput,
    answer_prompt,
    standup_prompt,
)

EXTRACT_TOKENS = 8000
DREAM_TOKENS = 32000
STANDUP_TOKENS = 4000
ANSWER_TOKENS = 4000  # 답은 짧지만 생각하는 모델은 생각한 글도 이 안에서 센다
# 추출에 주는 줄 하나의 글자 상한. SDK가 저장하는 줄 상한(folio_memory.transcripts.MAX_TEXT)과 같은 값이라 SDK가 올린 줄은 끝까지 간다.
# 다른 클라이언트는 더 긴 줄을 보낼 수 있어 상한은 남긴다.
EXTRACT_LINE_CHARS = 8000
CONTEXT_LINE_CHARS = 1000


def extract_line(ln: dict) -> str:
    """추출 요청 글에 들어가는 줄 하나. 추출이 입력 크기를 잴 때도 이 모양으로 잰다."""
    return f"[{ln['line_uuid']}] {ln['role']}: {ln['text'][:EXTRACT_LINE_CHARS]}"


def context_line(ln: dict) -> str:
    """앞선 대화 한 줄. 길면 뒤쪽만 준다: 답변의 제안과 되묻는 말은 끝에 있다."""
    text = ln["text"]
    return f"[{ln['line_uuid']}] {ln['role']}: {text if len(text) <= CONTEXT_LINE_CHARS else '…' + text[-CONTEXT_LINE_CHARS:]}"


def _held_before(e: dict) -> str:
    """지난 드림이 이 노트를 보류한 까닭 (pages/dream.py의 WHY_HELD). 처음 읽는 노트는 빈 글."""
    return f", 지난번에 보류함: {e['held_why']}" if e.get("held_why") else ""


def _body_note(p: dict) -> str:
    """페이지 제목 옆에 적는 말: 본문이 붙었으면 그 글자 수(모델은 6,000자 한도를 이 수로 셈한다), 아니면 안 보인다는 표시."""
    return f"본문 {len(p['current']):,}자" if p.get("full") else "본문 안 보임"


class PromptLLM(ABC):
    language = "한국어"  # 만든 뒤 설정에서 넣는다 (ai/runtime.py)

    def __init__(self, extract_model: str, dream_model: str):
        self.extract_model = extract_model
        self.dream_model = dream_model

    @abstractmethod
    def _parse[T: BaseModel](self, model: str, system: str, user: str, schema: type[T], purpose: str, max_tokens: int) -> tuple[T, Usage]:
        """모델을 한 번 불러 schema 모양의 답을 받는다. 출력 한도에서 잘리면 OutputTruncated, 입력이 한도를 넘어 거절되면 InputTooLong."""

    def extract(self, lines: list[dict], repo: str | None, today: str, context: Sequence[dict] = (), known: Sequence[str] = ()):
        """context: 이 줄들 바로 앞의 대화, known: 이 세션에서 이미 뽑은 노트. 둘 다 참고용이고 없으면 요청 글에 나오지 않는다."""
        body = "\n".join(extract_line(ln) for ln in lines)
        user = f"오늘: {today}\n저장소: {repo or '(없음)'}"
        if known:
            user += "\n\n이미 뽑은 노트:\n" + "\n".join(f"- {body}" for body in known)
        if context:
            user += "\n\n앞선 대화:\n" + "\n".join(context_line(ln) for ln in context)
        user += f"\n\n세션 기록:\n{body}"
        return self._parse(self.extract_model, in_language(EXTRACT_SYSTEM, self.language), user, Extraction, "extract", EXTRACT_TOKENS)

    def dream(
        self,
        profile: str,
        episodes: list[dict],
        pages: list[dict],
        today: str,
        briefs: dict[str, str] | None = None,
        profile_lines: list[dict] | None = None,
    ):
        """profile_lines: 나 프로필의 지금 줄 (id, section, status, origin, body). None이면 이 드림은 프로필을 고칠 수 없다."""
        ep = "\n".join(
            f"- id={e['id']} ({(e['occurred_at'] or e['received_at']).date()}, {e['kind']}, "
            f"repo={e['repo'] or '-'}, agent={e.get('agent') or '-'}{_held_before(e)}): {e['body']}"
            for e in episodes
        )
        pg = (
            "\n\n".join(
                f"### {p['type']}/{p['slug']} v{p['version']} — {p['title']} ({_body_note(p)})\n요약: {p['summary']}"
                + (f"\n{p['current']}" if p.get("full") else "")
                + (f"\n근거 노트 id: {', '.join(map(str, p['evidence']))}" if p.get("evidence") else "")
                for p in pages
            )
            or "(페이지 없음)"
        )
        if briefs is None:
            br = "(이 프로필 드림은 브리프를 고칠 수 없다)"
        else:
            br = "\n\n".join(f"### {k}\n{(v or '').strip() or '(비어 있음)'}" for k, v in briefs.items())
        if profile_lines is None:
            me = "(이 드림은 프로필을 고칠 수 없다. profile_ops는 빈 배열)"
        else:
            used = sum(len(x["body"]) + 3 for x in profile_lines if x["status"] == "active")
            me = f"(올라간 줄 약 {used:,}자 / 한도 {PROFILE_LIMIT:,}자)\n" + "\n".join(
                f"- 줄 id={x['id']} ({x['section']}, {x['status']}, {x['origin']}): {x['body']}" for x in profile_lines
            )
        user = (
            f"오늘: {today}\nprofile: {profile}\n\n## 지금 브리프 (1계층)\n{br}\n\n## 지금 프로필 줄\n{me}\n\n"
            f"## 지금 페이지\n{pg}\n\n## 새 노트\n{ep}"
        )
        return self._parse(self.dream_model, in_language(DREAM_SYSTEM, self.language), user, DreamOutput, "dream", DREAM_TOKENS)

    def review(self, profile: str, pages: list[dict], today: str):
        """pages: 돌아볼 페이지(첫 장)와 그와 가까운 페이지. 모두 본문까지 준다 (type, slug, version, title, summary, current)."""
        pg = "\n\n".join(
            f"### {p['type']}/{p['slug']} v{p['version']} — {p['title']} (본문 {len(p['current']):,}자)\n요약: {p['summary']}\n{p['current']}"
            for p in pages
        )
        user = f"오늘: {today}\nprofile: {profile}\n\n## 페이지\n{pg}"
        return self._parse(self.dream_model, in_language(REVIEW_SYSTEM, self.language), user, ReviewOutput, "dream", DREAM_TOKENS)

    def seed_profile(self, source: str):
        """사람이 쓴 공용 브리프를 나 프로필로 옮길 때 줄마다 갈 곳. source: 줄 번호를 붙인 원본."""
        return self._parse(self.dream_model, in_language(SEED_SYSTEM, self.language), source, ProfileSeed, "dream", DREAM_TOKENS)

    def standup(self, day: str, yesterday: list[dict], today: list[dict], previous: dict | None):
        user = standup_prompt(day, yesterday, today, previous)
        return self._parse(self.extract_model, in_language(STANDUP_SYSTEM, self.language), user, StandupOutput, "standup", STANDUP_TOKENS)

    def answer(self, question: str, today: str, memories: list[dict]):
        user = answer_prompt(question, today, memories)
        return self._parse(self.extract_model, in_language(ANSWER_SYSTEM, self.language), user, AnswerOutput, "answer", ANSWER_TOKENS)

    def suggest(self, topics: list[dict]):
        """topics: 최근에 바뀐 주제 (title, summary). 사용량은 answer로 함께 적는다."""
        user = "최근 주제:\n" + "\n".join(f"- {t['title']}: {t['summary']}" for t in topics)
        return self._parse(self.extract_model, in_language(SUGGEST_SYSTEM, self.language), user, QuestionsOutput, "answer", ANSWER_TOKENS)

    def check(self, uses: Collection[str] = ("extract", "dream")) -> list[Usage]:
        """고른 모델이 진짜로 쓸 수 있는지: 실제와 같은 답 모양·출력 한도로 빈 요청을 한 번씩."""
        user = "연결 확인이다. 처리할 기록이 없다. 배열은 모두 빈 배열로, 글은 '없음'으로 답한다."
        asks: list[tuple[str, type[BaseModel], int]] = []
        if "extract" in uses:
            asks += [(self.extract_model, Extraction, EXTRACT_TOKENS), (self.extract_model, StandupOutput, STANDUP_TOKENS)]
        if "dream" in uses:
            asks.append((self.dream_model, DreamOutput, DREAM_TOKENS))
        return [self._parse(model, "너는 기억 정리 도구다.", user, schema, "check", limit)[1] for model, schema, limit in asks]


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """OpenAI·Gemini가 함께 받는 JSON 스키마: 모든 칸 필수, 값 제한은 설명 글로 (제한은 받은 뒤 pydantic이 확인한다)."""
    schema = anthropic.transform_schema(model)

    def fix(node: Any) -> Any:
        if isinstance(node, list):
            return [fix(x) for x in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:  # $ref 옆에는 다른 칸을 둘 수 없다
            return {"$ref": node["$ref"]}
        out = {k: ({n: fix(v) for n, v in node[k].items()} if k in ("properties", "$defs") else fix(node[k])) for k in node if k != "title"}
        if "enum" in out and "type" not in out:
            out["type"] = "string"
        if "properties" in out:
            out["required"] = list(out["properties"])
            out["additionalProperties"] = False
        return out

    return fix(schema)
