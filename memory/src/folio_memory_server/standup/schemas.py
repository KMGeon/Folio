"""스탠드업 요청·응답 모양. 항목 모양은 AI 결과와 같다 (providers/llm/schemas.py)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from folio_memory_server.providers.llm.schemas import STANDUP_ITEMS_MAX, StandupItem

SECTIONS = ("yesterday", "today", "blockers")


class StandupIn(BaseModel):
    """사람이 고친 세 칸 전체 (순서 그대로 저장)."""

    yesterday: list[StandupItem] = Field(default_factory=list, max_length=STANDUP_ITEMS_MAX)
    today: list[StandupItem] = Field(default_factory=list, max_length=STANDUP_ITEMS_MAX)
    blockers: list[StandupItem] = Field(default_factory=list, max_length=STANDUP_ITEMS_MAX)
