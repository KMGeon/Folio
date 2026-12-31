"""물어보기 요청 모양."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, StringConstraints

QUESTION_MAX = 500


class AskIn(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=QUESTION_MAX)]
    profile: str | None = None
