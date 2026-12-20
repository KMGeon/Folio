"""검색 요청 모양."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RecallIn(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(5, ge=1, le=20)
    min_score: float = 0.0
    session_id: str | None = None
    profile: str | None = None
    repo: str | None = None
    agent: str | None = None
    type: str | None = None
    include_evidence: bool = False
    rerank: bool = True
