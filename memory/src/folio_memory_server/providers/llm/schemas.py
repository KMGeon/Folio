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


class Extraction(BaseModel):
    notes: list[ExtractedNote]


# ── 드림 결과 ──


class PageWrite(BaseModel):
    type: PageType
    slug: str
    title: str
    summary: str = Field(description="200자 이하 한 줄 요약")
    current: str = Field(description="페이지 Current 전체 본문 (고친 뒤 전체)")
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


class DreamOutput(BaseModel):
    writes: list[PageWrite]
    already_known: list[UsedRef] = Field(description="이미 페이지에 있는 사실이라 근거로만 연결할 노트")
    kept: list[int] = Field(description="일회성 기록이라 페이지에 넣지 않을 노트 id")
    held: list[int] = Field(description="확신이 없어 보류할 노트 id")
    cards: list[CardProposal]
    summary: str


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


BRIEF_MIN_EVIDENCE = 5  # 브리프는 서로 다른 노트 5개 이상에서 되풀이된 것만 (드림 카드)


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
