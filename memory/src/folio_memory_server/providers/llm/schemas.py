"""추출·드림 결과 모양 (Anthropic 구조화 출력에 그대로 쓴다)."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

PageType = Literal["work", "entity", "playbook", "reference"]


# ── 추출 결과 ──


class ExtractedNote(BaseModel):
    body: str = Field(description="한 가지 사실·결정·방법을 담은 독립된 노트 (한국어, 기술 용어는 원문)")
    line_uuids: list[str] = Field(description="근거가 된 줄 uuid, 첫 줄이 맨 앞")
    said_by_user: bool = Field(default=False, description="사용자가 직접 말했거나, 받아들였거나, 고쳐 준 것인가. 짐작이면 false")


class Extraction(BaseModel):
    notes: list[ExtractedNote]


# ── 드림 결과 ──


class LineEdit(BaseModel):
    """있는 페이지에서 고칠 곳 하나. 반영은 pages/page_edits.py가 한다."""

    op: Literal["add", "replace", "remove"]
    old: str | None = Field(default=None, description="replace·remove: 바꾸거나 뺄 줄을 본문에서 글자 그대로 (한 줄 전체). add는 null")
    new: str | None = Field(default=None, description="add·replace: 새 줄. remove는 null")
    under: str | None = Field(default=None, description="add만: 이 줄을 넣을 소제목 줄을 그대로 (예: '## 결제'). 본문 끝에 넣으면 null")


class PageWrite(BaseModel):
    type: PageType
    slug: str
    title: str
    summary: str = Field(description="200자 이하 한 줄 요약")
    current: str | None = Field(default=None, description="새 페이지를 만들 때만: 전체 본문. 있는 페이지를 고칠 때는 null")
    edits: list[LineEdit] = Field(default_factory=list, description="있는 페이지를 고칠 때만: 고칠 곳. 새 페이지는 빈 배열")
    repo: str | None = None
    change: str = Field(description="무엇이 바뀌었나: 'A → B (언제, 근거)' 또는 '추가: ...'")
    episode_ids: list[int] = Field(description="이 변경의 근거 노트 id")


class UsedRef(BaseModel):
    episode_id: int
    type: PageType
    slug: str


class CardProposal(BaseModel):
    kind: Literal["page_edit", "page_merge", "page_split", "brief_edit", "promote_shared"]
    title: str
    reason: str
    payload_json: str = Field(description="카드 내용 JSON 문자열. 모양은 kind마다 정해져 있다 (지시문 참고)")


PROFILE_LIMIT = 3000  # 나 프로필(공용 브리프) 본문 글자 수
PROFILE_LINE_MAX = 300  # 드림이 쓰는 한 줄. 한 줄이 다른 줄을 다 밀어내지 못하게 한다
ProfileSection = Literal["me", "preference", "correction"]


class ProfileOp(BaseModel):
    """나 프로필에 할 일 하나. 받을지는 pages/profile_lines.py가 노트의 출처와 세션으로 정한다."""

    op: Literal["add", "revise", "support", "merge"]
    section: ProfileSection | None = Field(default=None, description="add만: me(나) · preference(선호) · correction(교정받은 것)")
    line_ids: list[int] = Field(default_factory=list, description="revise·support는 줄 id 하나, merge는 둘 이상. add는 빈 배열")
    body: str | None = Field(default=None, description="add·revise·merge의 새 한 줄 (300자 이하). support는 null")
    episode_ids: list[int] = Field(default_factory=list, description="그 말이 담긴 새 노트 id. merge는 빈 배열")


class DreamOutput(BaseModel):
    writes: list[PageWrite]
    already_known: list[UsedRef] = Field(description="이미 페이지에 있는 사실이라 근거로만 연결할 노트")
    need_body: list[UsedRef] = Field(default_factory=list, description="알맞은 페이지가 있는데 본문이 안 보여 정하지 못한 노트와 그 페이지")
    kept: list[int] = Field(description="일회성 기록이라 페이지에 넣지 않을 노트 id")
    held: list[int] = Field(description="확신이 없어 보류할 노트 id")
    cards: list[CardProposal]
    profile_ops: list[ProfileOp] = Field(default_factory=list, description="나 프로필에서 고칠 줄. 없으면 빈 배열")
    summary: str


class SeedItem(BaseModel):
    to: Literal["profile", "rule", "drop"] = Field(description="profile(프로필 줄) · rule(지침 파일로 옮길 규칙) · drop(뺄 것)")
    section: ProfileSection | None = Field(default=None, description="profile만: me(나) · preference(선호) · correction(교정받은 것)")
    body: str = Field(description="profile이면 프로필에 넣을 한 줄 (300자 이하), 아니면 까닭")
    source_ids: list[str] = Field(description="이 항목이 나온 원본 줄 번호 (예: S3, M12)")


class ProfileSeed(BaseModel):
    """사람이 쓴 공용 브리프를 나 프로필로 옮길 때 줄마다 갈 곳."""

    items: list[SeedItem]


def card_payload(card: CardProposal) -> dict:
    try:
        v = json.loads(card.payload_json)
        return v if isinstance(v, dict) else {"value": v}
    except json.JSONDecodeError:
        return {"raw": card.payload_json}


# ── 카드 내용 모양 (kind마다 하나). 드림이 만들 때와 반영할 때 둘 다 이것으로 검사한다 ──

MAX_CURRENT = 6000


class PageRef(BaseModel):
    type: PageType
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")


class PageEditPayload(BaseModel):
    page: PageRef
    new_type: PageType | None = None
    new_slug: str | None = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    title: str | None = Field(None, max_length=200)


class PageMergePayload(BaseModel):
    source: PageRef
    target: PageRef
    merged_current: str = Field(min_length=1, max_length=MAX_CURRENT)
    target_profile: Literal["same", "shared"] = "same"  # shared는 서버(공용 승격)만 만든다. 드림 카드는 same만
    target_version: int | None = None  # 카드를 만들 때 target 버전. 다르면 stale (source는 base_version)


class NewPage(BaseModel):
    type: PageType
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    title: str = Field(max_length=200)
    summary: str = Field("", max_length=200)
    current: str = Field(min_length=1, max_length=MAX_CURRENT)


class PageSplitPayload(BaseModel):
    page: PageRef
    new_pages: list[NewPage] = Field(min_length=1)
    hub_current: str | None = Field(None, max_length=MAX_CURRENT)


# ── 드림이 내는 합치기 · 나누기 카드의 모양. 본문은 적지 않는다: 옮기는 일은 pages/page_edits.py가 하고, 그 결과를 위의 모양으로 저장한다 ──


class MergeProposal(BaseModel):
    source: PageRef
    target: PageRef


class SplitPart(BaseModel):
    type: PageType
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    title: str = Field(max_length=200)
    summary: str = Field("", max_length=200)
    sections: list[str] = Field(default_factory=list)  # 옮길 소제목 줄 (그 아래 줄이 함께 간다)
    lines: list[str] = Field(default_factory=list)  # 소제목 없이 옮길 줄 (본문의 줄 그대로)


class SplitProposal(BaseModel):
    page: PageRef
    new_pages: list[SplitPart] = Field(min_length=1)


# ── 돌아보기 결과 (pages/review.py). 본문은 받지 않는다: 고칠 줄과, 무엇을 어디로 옮길지만 ──


class PageFix(BaseModel):
    page: PageRef
    edits: list[LineEdit] = Field(description="바꿀 줄(replace)과 뺄 줄(remove). 새 사실을 더하지 않는다")
    change: str = Field(description="무엇을 왜 고쳤나")


class MergeOp(BaseModel):
    source: PageRef = Field(description="없어질 페이지")
    target: PageRef = Field(description="남을 페이지")
    reason: str


class SplitOp(BaseModel):
    page: PageRef
    new_pages: list[SplitPart]
    reason: str


class RenameOp(BaseModel):
    page: PageRef
    new_type: PageType | None = None
    new_slug: str | None = None
    title: str | None = None
    reason: str


class ReviewOutput(BaseModel):
    fixes: list[PageFix] = Field(description="어긋나거나 겹친 줄 고치기. 없으면 빈 배열")
    merges: list[MergeOp] = Field(description="같은 주제의 두 페이지 합치기. 없으면 빈 배열")
    splits: list[SplitOp] = Field(description="여러 주제가 섞여 긴 페이지 나누기. 없으면 빈 배열")
    renames: list[RenameOp] = Field(description="내용과 맞지 않는 이름·종류 바꾸기. 없으면 빈 배열")
    summary: str


BRIEF_MIN_EVIDENCE = 5  # 에이전트 칸은 서로 다른 노트 5개 이상에서 되풀이된 것만 (드림 카드)


class BriefEditPayload(BaseModel):
    scope: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")  # 'shared' 또는 에이전트 이름
    body: str = Field(max_length=6000)
    evidence_episode_ids: list[int] = Field(default_factory=list)  # 드림 카드의 근거 노트. 사람이 직접 고칠 땐 비어 있다


class PromoteSharedPayload(BaseModel):
    page: PageRef


CARD_PAYLOADS: dict[str, type[BaseModel]] = {
    "page_edit": PageEditPayload,
    "page_merge": PageMergePayload,
    "page_split": PageSplitPayload,
    "brief_edit": BriefEditPayload,
    "promote_shared": PromoteSharedPayload,
}


def card_pages(kind: str, payload: dict) -> list[tuple[str, str, bool]]:
    """카드가 건드리는 페이지 (type, slug, 공용인가) 목록. 고정 검사·같은 드림에서 쓴 페이지 검사에 쓴다."""
    out = []
    for k in ("page", "source", "target"):
        r = payload.get(k)
        if isinstance(r, dict) and "type" in r and "slug" in r:
            shared = k == "target" and payload.get("target_profile") == "shared"
            out.append((r["type"], r["slug"], shared))
    return out


# ── 스탠드업 결과 (홈 화면) ──

STANDUP_ITEM_MAX = 300  # 한 줄 글자 수
STANDUP_ITEMS_MAX = 12  # 한 칸 항목 수


class StandupItem(BaseModel):
    text: str = Field(min_length=1, max_length=STANDUP_ITEM_MAX, description="한 문장 (한국어, ~했다/~한다로 끝남)")
    tags: list[str] = Field(default_factory=list, max_length=4, description="근거 이름표: 'PR #31', 에이전트 이름, 저장소 이름 등 짧게")
    episode_ids: list[int] = Field(default_factory=list, max_length=20, description="근거 노트 id")


class StandupOutput(BaseModel):
    yesterday: list[StandupItem] = Field(max_length=STANDUP_ITEMS_MAX, description="어제 한 일")
    today: list[StandupItem] = Field(max_length=STANDUP_ITEMS_MAX, description="오늘 할 일")
    blockers: list[StandupItem] = Field(max_length=STANDUP_ITEMS_MAX, description="막힌 일")


def standup_prompt(day: str, yesterday: list[dict], today: list[dict], previous: dict | None) -> str:
    """스탠드업 요청 글. 노트 dict: id, at(시:분), agent, repo, body."""

    def notes(rows: list[dict]) -> str:
        return "\n".join(f"- id={e['id']} {e['at']} [{e['agent'] or '-'} · {e['repo'] or '-'}] {e['body'][:500]}" for e in rows) or "(없음)"

    prev = "(없음)"
    if previous:
        prev = "\n".join(f"- [{k}] {it.get('text', '')}" for k in ("today", "blockers") for it in previous.get(k, [])) or "(없음)"
    return f"오늘: {day}\n\n## 지난 스탠드업\n{prev}\n\n## 어제 노트\n{notes(yesterday)}\n\n## 오늘 노트 (지금까지)\n{notes(today)}"


# ── 한 일 정리 결과 (worklog/). 한도는 설명 글로만 적는다: 글 하나가 길다고 하루가 통째로 실패하지 않게, 자르는 일은 저장하는 쪽이 한다 ──


class LineSpan(BaseModel):
    first: int = Field(description="이어진 구간의 첫 줄 번호")
    last: int = Field(description="그 구간의 마지막 줄 번호")


class StepLine(BaseModel):
    line: int = Field(description="그 일이 일어난 줄의 번호. 화면의 시각은 이 줄에서 나온다")
    text: str = Field(description="그때 있었던 일 하나 (한국어, 40자 안팎). 예: 'PR #12 병합'")


class WorkPiece(BaseModel):
    """한 대화 안에서 한 일 하나."""

    title: str = Field(description="무엇이 되었는지 드러나는 '~했다' 한 문장 (한국어, 기술 용어는 원문, 40자 안팎)")
    detail: str = Field(description="왜 했고 무엇이 달라졌는지 한두 문장 (한국어, 200자 안팎)")
    spans: list[LineSpan] = Field(description="이 일을 한 줄 번호의 구간들. 구간 하나는 한 대화 안에 있다")
    outputs: list[str] = Field(description="그 일이 남긴 결과물을 짧게, 5개 안쪽. 예: 'PR #12 병합', '0.3.0 냄'. 없으면 빈 배열")
    is_done: bool = Field(description="사용자가 바란 결과가 나왔는가")
    steps: list[StepLine] = Field(description="시각과 함께 떠올릴 순간, 5개 안쪽. 없으면 빈 배열")
    todos: list[str] = Field(description="대화가 끝났을 때 아직 남은 일, 한 줄에 하나. 없으면 빈 배열")
    decisions: list[str] = Field(description="사용자가 정한 것, 한 줄에 하나. 없으면 빈 배열")


class WorkPieces(BaseModel):
    pieces: list[WorkPiece]


class WorkMerge(BaseModel):
    """하루의 한 일 하나. 여러 대화의 조각을 합친 것이다."""

    title: str = Field(description="무엇이 되었는지 드러나는 '~했다' 한 문장 (한국어, 기술 용어는 원문, 40자 안팎)")
    detail: str = Field(description="왜 했고 무엇이 달라졌는지 한두 문장 (한국어, 200자 안팎)")
    piece_ids: list[int] = Field(description="이 일에 들어가는 모든 조각의 id")
    outputs: list[str] = Field(description="그 일이 남긴 결과물을 짧게, 5개 안쪽. 없으면 빈 배열")
    is_done: bool = Field(description="하루가 끝났을 때 사용자가 바란 결과가 나와 있는가")
    todos: list[str] = Field(description="하루가 끝났을 때 아직 남은 일, 한 줄에 하나. 없으면 빈 배열")
    decisions: list[str] = Field(description="사용자가 정한 것, 한 줄에 하나. 없으면 빈 배열")


class WorkDay(BaseModel):
    summary: str = Field(description="그날을 한 문장으로 (한국어, 60자 안팎). 한 일이 없으면 빈 글")
    entries: list[WorkMerge]


class ProjectLine(BaseModel):
    project: str = Field(description="받은 프로젝트 이름 그대로")
    text: str = Field(description="그 프로젝트에서 이번 주에 한 일 한 문장 (한국어, 60자 안팎)")


class WorkWeek(BaseModel):
    summary: str = Field(description="그 주를 한 문장으로 (한국어, 60자 안팎). 한 일이 없으면 빈 글")
    projects: list[ProjectLine]
    closed_todo_ids: list[int] = Field(description="그 주 안에서 나중에 끝난 남은 일의 id. 없으면 빈 배열")


# ── 기억에 물어보기 (ask/) ──


class AnswerOutput(BaseModel):
    found: bool = Field(description="찾은 기억에 물음의 답이 적혀 있는가")
    answer: str = Field(description="물음에 바로 답하는 한 문장 (60자 안팎). found가 false면 빈 글")
    detail: str = Field(description="답을 이해하는 데 필요한 배경 두세 문장: 언제, 왜, 무엇이 바뀌었나. 더할 것이 없으면 빈 글")
    sources: list[int] = Field(description="답이 적혀 있는 기억의 번호, 가장 중요한 것부터 셋까지. found가 false면 빈 배열")
    near: list[int] = Field(
        description="found가 false일 때: 물음이 가리키는 바로 그 대상을 다루는 주제 페이지의 번호, 둘까지. 없으면 빈 배열"
    )


class QuestionsOutput(BaseModel):
    questions: list[str] = Field(description="단추에 넣을 질문 네 개")


def answer_prompt(question: str, today: str, memories: list[dict]) -> str:
    """물음에 답하는 요청 글. 기억 dict: title(노트는 None), date, text, notes[{date, text}]. 번호는 1부터."""

    def one(n: int, m: dict) -> str:
        kind = f"주제 페이지 '{m['title']}'" if m["title"] else "노트"
        notes = "".join(f"\n(이 페이지의 근거 노트, {x['date'] or '날짜 모름'}) {x['text']}" for x in m["notes"])
        return f"### 기억 {n} · {kind} · {m['date'] or '날짜 모름'}\n{m['text']}{notes}"

    return f"오늘: {today}\n물음: {question}\n\n## 찾은 기억\n" + "\n\n".join(one(i, m) for i, m in enumerate(memories, 1))
