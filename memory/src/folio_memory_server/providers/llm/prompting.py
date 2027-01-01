"""추출·드림·스탠드업·한 일 정리 요청 글. 어느 회사 모델이든 같은 지시문과 같은 답 모양을 쓴다 (회사별 파일은 보내는 법만 안다)."""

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
    WORK_DAY_SYSTEM,
    WORK_PIECES_SYSTEM,
    WORK_WEEK_SYSTEM,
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
    WorkDay,
    WorkPieces,
    WorkWeek,
    answer_prompt,
    standup_prompt,
)

EXTRACT_TOKENS = 8000
DREAM_TOKENS = 32000
STANDUP_TOKENS = 4000
# 추출보다 크다: 생각에 쓴 토큰도 한도에 들고, 하루로 합치는 답이 잘려 반씩 물으면 앞뒤 절반이 서로를 못 봐 같은 일이 두 줄로 갈라진다.
WORK_TOKENS = 32000
ANSWER_TOKENS = 4000  # 답은 짧지만 생각하는 모델은 생각한 글도 이 안에서 센다
# 추출에 주는 줄 하나의 글자 상한. SDK가 저장하는 줄 상한(folio_memory.transcripts.MAX_TEXT)과 같은 값이라 SDK가 올린 줄은 끝까지 간다.
# 다른 클라이언트는 더 긴 줄을 보낼 수 있어 상한은 남긴다.
EXTRACT_LINE_CHARS = 8000
CONTEXT_LINE_CHARS = 1000
# 한 일 정리에 주는 줄 하나: 무엇을 하려 했는지는 앞에, 무엇이 되었는지는 뒤에 있다. 하루치를 읽으므로 가운데는 줄인다.
WORK_HEAD_CHARS, WORK_TAIL_CHARS = 400, 200
# 드림 요청 글의 페이지 목록을 끊는 자리: 끝과, 그 앞의 LIST_STEP 배수 둘. 캐시는 끊은 자리까지만 다시 읽는다.
# 목록은 줄이 바뀐 지 오래된 것부터라(pages/dream.py) 바뀌는 곳은 대개 끝이고, 그 앞 자리까지는 지난 호출과 같은 글이다.
# 운영 기록을 다시 돌려 25 · 50 · 100장과 섞은 자리를 견줬고 차이가 작아 가장 단순한 것을 골랐다 (docs/PERFORMANCE.md)
LIST_STEP = 50
LIST_CUTS = 3
_SPEAKER = {"user": "사용자", "assistant": "에이전트"}  # 나머지(automation 등)는 사람도 답도 아니라 '자동'이다


def extract_line(ln: dict) -> str:
    """추출 요청 글에 들어가는 줄 하나. 추출이 입력 크기를 잴 때도 이 모양으로 잰다."""
    return f"[{ln['line_uuid']}] {ln['role']}: {ln['text'][:EXTRACT_LINE_CHARS]}"


def context_line(ln: dict) -> str:
    """앞선 대화 한 줄. 길면 뒤쪽만 준다: 답변의 제안과 되묻는 말은 끝에 있다."""
    text = ln["text"]
    return f"[{ln['line_uuid']}] {ln['role']}: {text if len(text) <= CONTEXT_LINE_CHARS else '…' + text[-CONTEXT_LINE_CHARS:]}"


def _one_line(text: str) -> str:
    """줄바꿈을 빈칸으로. 남겨 두면 글 속의 '## 대화 2' 같은 말이 요청 글의 머리로 읽힌다."""
    return " ".join(row for row in map(str.strip, text.splitlines()) if row)


def work_head(number: int, ln: dict) -> str:
    """조각 뽑기 요청 글에서 대화가 바뀔 때마다 붙는 머리."""
    return f"\n## 대화 {number} ({ln['tool'] or '-'} · {ln['repo'] or '-'})"


def work_line(ln: dict) -> str:
    """조각 뽑기 요청 글에 들어가는 줄 하나. 묶음을 나눌 때도 머리와 이 모양으로 잰다. at은 '시:분'이다."""
    text = _one_line(ln["text"])
    if len(text) > WORK_HEAD_CHARS + WORK_TAIL_CHARS:
        text = f"{text[:WORK_HEAD_CHARS]} … {text[-WORK_TAIL_CHARS:]}"
    return f"{ln['n']} {ln['at']} {_SPEAKER.get(ln['role'], '자동')}: {text}"


def work_piece(p: dict) -> str:
    """하루 합치기 요청 글에 들어가는 조각 하나. 조각이 예산에 드는지도 이 모양으로 잰다. 빈 칸은 적지 않는다."""
    head = f"- id={p['id']} {p['at']} {p['minutes']}분 [{p['repo'] or '-'}] ({_done(p)}) {_one_line(p['title'])}"
    rows = [("설명", [p["detail"]]), ("나온 것", p["outputs"]), ("남은 일", p["todos"]), ("정한 것", p["decisions"])]
    return head + "".join(f"\n  {name}: {' / '.join(_one_line(x) for x in texts)}" for name, texts in rows if any(texts))


def _done(work: dict) -> str:
    return "끝남" if work["is_done"] else "안 끝남"


def _held_before(e: dict) -> str:
    """지난 드림이 이 노트를 보류한 까닭 (pages/dream.py의 WHY_HELD). 처음 읽는 노트는 빈 글."""
    return f", 지난번에 보류함: {e['held_why']}" if e.get("held_why") else ""


def page_list(pages: Sequence[dict]) -> list[str]:
    """드림 요청 글의 맨 앞에 놓는 페이지 목록(모든 페이지의 제목과 요약)을 끊는 자리에서 나눈 덩어리. 이어 붙이면 목록 전체다.

    호출마다 달라지는 것(판 번호, 본문, 본문을 붙였는지)은 넣지 않는다. 페이지의 줄이 그대로면 그 줄까지의 글도 그대로여야 캐시가 읽는다."""
    rows = [f"### {p['type']}/{p['slug']} — {p['title']}\n요약: {p['summary']}\n\n" for p in pages] or ["(페이지 없음)\n\n"]
    cuts = [*range(LIST_STEP, len(rows), LIST_STEP)][-(LIST_CUTS - 1) :] + [len(rows)]
    blocks = ["".join(rows[a:b]) for a, b in zip([0, *cuts], cuts, strict=False)]
    return ["## 지금 페이지 (제목과 요약)\n" + blocks[0], *blocks[1:]]


def shown_page(p: dict) -> str:
    """본문을 붙인 페이지 하나. 글자 수는 모델이 6,000자 한도를 셈하는 데 쓴다."""
    evidence = f"\n근거 노트 id: {', '.join(map(str, p['evidence']))}" if p.get("evidence") else ""
    return f"### {p['type']}/{p['slug']} v{p['version']} — {p['title']} (본문 {len(p['current']):,}자)\n요약: {p['summary']}\n{p['current']}{evidence}"


class PromptLLM(ABC):
    language = "한국어"  # 만든 뒤 설정에서 넣는다 (ai/runtime.py)

    def __init__(self, extract_model: str, dream_model: str):
        self.extract_model = extract_model
        self.dream_model = dream_model

    @abstractmethod
    def _parse[T: BaseModel](self, model: str, system: str, user: str, schema: type[T], purpose: str, max_tokens: int) -> tuple[T, Usage]:
        """모델을 한 번 불러 schema 모양의 답을 받는다. 출력 한도에서 잘리면 OutputTruncated, 입력이 한도를 넘어 거절되면 InputTooLong."""

    def _parse_after[T: BaseModel](
        self, model: str, system: str, front: Sequence[str], user: str, schema: type[T], purpose: str, max_tokens: int
    ) -> tuple[T, Usage]:
        """front 뒤에 user를 이어 묻는다. front는 호출마다 거의 같은 앞부분을 끊는 자리에서 나눈 덩어리다.

        모델이 읽는 글은 어느 회사든 같다. 덩어리 끝에 캐시 자리를 둘 줄 아는 회사만 이 함수를 고쳐 쓴다 (anthropic.py)."""
        return self._parse(model, system, "".join(front) + user, schema, purpose, max_tokens)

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
        shown = "\n\n".join(shown_page(p) for p in pages if p.get("full")) or "(없음)"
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
        # 페이지 목록이 맨 앞이다: 호출마다 거의 같은 글이라 캐시가 읽는다. 날짜처럼 달라지는 것은 모두 그 뒤에 둔다
        user = (
            f"오늘: {today}\nprofile: {profile}\n\n## 지금 브리프 (1계층)\n{br}\n\n## 지금 프로필 줄\n{me}\n\n"
            f"## 본문을 보여 주는 페이지\n{shown}\n\n## 새 노트\n{ep}"
        )
        system = in_language(DREAM_SYSTEM, self.language)
        return self._parse_after(self.dream_model, system, page_list(pages), user, DreamOutput, "dream", DREAM_TOKENS)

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

    def work_pieces(self, lines: list[dict]):
        """대화의 줄에서 한 일 조각을 뽑는다. lines: n(줄 번호), conversation(대화 id), tool, repo, at(시:분), role, text."""
        numbers: dict[str, int] = {}
        rows, last = [], None
        for ln in lines:
            if ln["conversation"] != last:
                last = ln["conversation"]
                rows.append(work_head(numbers.setdefault(last, len(numbers) + 1), ln))
            rows.append(work_line(ln))
        user = "그날의 대화:\n" + "\n".join(rows)
        return self._work(WORK_PIECES_SYSTEM, user, WorkPieces)

    def work_day(self, day: str, pieces: list[dict]):
        """조각을 하루의 한 일로 합친다. pieces: id, at(시:분), minutes, repo, title, detail, outputs, is_done, todos, decisions."""
        user = f"날짜: {day}\n\n## 조각\n" + ("\n".join(map(work_piece, pieces)) or "(없음)")
        return self._work(WORK_DAY_SYSTEM, user, WorkDay)

    def work_week(self, week: str, entries: list[dict], todos: list[dict], projects: list[str]):
        """entries: id, day, repo, minutes, title, detail, is_done. todos: id, day, text. projects: 한 문장씩 받을 이름."""
        work = "\n".join(
            f"- id={e['id']} {e['day']} [{e['repo'] or '-'}] {e['minutes']}분 ({_done(e)}) {_one_line(e['title'])}"
            + (f" — {_one_line(e['detail'])}" if e["detail"] else "")
            for e in entries
        )
        left = "\n".join(f"- id={t['id']} {t['day']} {_one_line(t['text'])}" for t in todos)
        names = "\n".join(f"- {name}" for name in projects)
        user = f"주: {week}\n\n## 프로젝트\n{names or '(없음)'}\n\n## 한 일\n{work or '(없음)'}\n\n## 남은 일\n{left or '(없음)'}"
        return self._work(WORK_WEEK_SYSTEM, user, WorkWeek)

    def _work[T: BaseModel](self, system: str, user: str, schema: type[T]) -> tuple[T, Usage]:
        return self._parse(self.extract_model, in_language(system, self.language), user, schema, "worklog", WORK_TOKENS)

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
            asks += [
                (self.extract_model, Extraction, EXTRACT_TOKENS),
                (self.extract_model, StandupOutput, STANDUP_TOKENS),
                (self.extract_model, WorkDay, WORK_TOKENS),
            ]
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
