"""받기 요청 모양."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class EpisodeIn(BaseModel):
    body: str = Field(min_length=1, max_length=20000)
    idempotency_key: str = Field(min_length=1, max_length=300)
    kind: str = "event"
    occurred_at: datetime | None = None
    session_id: str | None = None
    profile: str | None = None
    repo: str | None = None
    agent: str | None = None


class Line(BaseModel):
    uuid: str
    role: str
    text: str
    ts: datetime | None = None


class LinesIn(BaseModel):
    lines: list[Line] = Field(max_length=2000)
    flush: bool = False  # 세션이 끝났거나 대화를 압축한다: 기다리지 않고 지금 노트를 뽑는다
    profile: str | None = None
    repo: str | None = None
    agent: str | None = None
