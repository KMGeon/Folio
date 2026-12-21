"""LLM 공통 모양."""

from __future__ import annotations

from typing import Protocol

from ..base import Usage
from .schemas import DreamOutput, Extraction


class LLM(Protocol):
    extract_model: str
    dream_model: str

    def extract(self, lines: list[dict], repo: str | None, today: str) -> tuple[Extraction, Usage | None]: ...

    def dream(
        self, profile: str, episodes: list[dict], pages: list[dict], today: str, briefs: dict[str, str] | None = None
    ) -> tuple[DreamOutput, Usage | None]: ...
