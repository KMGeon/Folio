"""검색 요청 모양."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RecallIn(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(5, ge=1, le=20)
    min_score: float = 0.0
    # "auto": 재정렬 모델이 답한 검색은 min_score와 숫자로 견주고, 답하지 못한 검색은 근거(뜻의 가까움·맞은 낱말)로 판정한다.
    # "score": 언제나 숫자로 견준다
    gate: Literal["auto", "score"] = "auto"
    session_id: str | None = None
    profile: str | None = None
    repo: str | None = None
    agent: str | None = None  # 도구 이름 (claude-code · cli · mcp …). 찾기 기록에만 쓴다
    type: str | None = None
    include_evidence: bool = False
    rerank: bool = True


class RelatedIn(BaseModel):
    """기준 기억: 검색 결과의 `id`("page:3", "episode:12") 또는 페이지 `type`+`slug`."""

    id: str | None = Field(None, pattern=r"^(page|episode):[0-9]{1,18}$")
    type: str | None = None
    slug: str | None = None
    top_k: int = Field(5, ge=1, le=20)
    profile: str | None = None
    repo: str | None = None
    include_evidence: bool = False
