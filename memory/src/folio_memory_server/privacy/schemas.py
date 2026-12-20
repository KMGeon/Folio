"""가리기 요청 모양."""

from __future__ import annotations

from pydantic import BaseModel


class RedactIn(BaseModel):
    phrases: list[str] = []
    reason: str
