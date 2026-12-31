"""받기 요청 모양."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class EpisodeIn(BaseModel):
    body: str = Field(min_length=1, max_length=20000)
    idempotency_key: str = Field(min_length=1, max_length=300)
    kind: str = Field(
        "event",
        description="event: 직접 남긴 기억 (기본). note: 대화에서 뽑은 것과 같은 노트. 둘 다 드림이 페이지로 정리한다. "
        "legacy: 다른 곳에서 한꺼번에 옮겨 넣는 기억. 검색은 되지만 드림과 하루 정리에는 들어가지 않고, 나중에 종류를 바꿀 수 없다.",
    )
    occurred_at: datetime | None = None
    session_id: str | None = None
    profile: str | None = None
    repo: str | None = None
    agent: str | None = None  # 도구 이름 (claude-code·codex·mcp …). 에이전트 이름은 X-Folio-Agent나 키가 정한다
    # 누구 말인가: user(사용자가 직접 말함) · inferred(AI의 짐작). 없으면 모름으로 남고 직접 한 말로 치지 않는다
    origin: Literal["user", "inferred"] | None = None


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
    agent: str | None = None  # 도구 이름 (claude-code·codex·mcp …). 에이전트 이름은 X-Folio-Agent나 키가 정한다
