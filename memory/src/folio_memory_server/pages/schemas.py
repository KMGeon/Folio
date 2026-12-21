"""브리프 요청 모양. 칸(scope)은 'shared'(모든 에이전트) 또는 에이전트 이름."""

from __future__ import annotations

from pydantic import BaseModel, Field

BRIEF_LIMIT = 6000  # 한 칸 글자 수 (DB 검사 규칙과 같다)
SCOPE_PATTERN = r"^[a-z0-9][a-z0-9-]{0,39}$"
SHARED = "shared"
DEFAULT_AGENTS = ("claude-code", "antigravity")  # 브리프 화면에 늘 보이는 에이전트 칸


class BriefIn(BaseModel):
    scope: str = Field(pattern=SCOPE_PATTERN)
    body: str = Field(max_length=BRIEF_LIMIT)
