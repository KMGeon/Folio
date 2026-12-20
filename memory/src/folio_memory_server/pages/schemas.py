"""브리프 요청 모양."""

from __future__ import annotations

from pydantic import BaseModel, Field


class BriefIn(BaseModel):
    kind: str
    body: str = Field(max_length=4000)
