"""LLM 공통 모양."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from ..base import Usage
from .schemas import (
    AnswerOutput,
    DreamOutput,
    Extraction,
    ProfileSeed,
    QuestionsOutput,
    ReviewOutput,
    StandupOutput,
    WorkDay,
    WorkPieces,
    WorkWeek,
)


class LLM(Protocol):
    extract_model: str
    dream_model: str

    def extract(
        self, lines: list[dict], repo: str | None, today: str, context: Sequence[dict] = (), known: Sequence[str] = ()
    ) -> tuple[Extraction, Usage | None]: ...

    def dream(
        self,
        profile: str,
        episodes: list[dict],
        pages: list[dict],
        today: str,
        briefs: dict[str, str] | None = None,
        profile_lines: list[dict] | None = None,
    ) -> tuple[DreamOutput, Usage | None]: ...

    def review(self, profile: str, pages: list[dict], today: str) -> tuple[ReviewOutput, Usage | None]: ...

    def seed_profile(self, source: str) -> tuple[ProfileSeed, Usage | None]: ...

    def standup(self, day: str, yesterday: list[dict], today: list[dict], previous: dict | None) -> tuple[StandupOutput, Usage | None]: ...

    def work_pieces(self, lines: list[dict]) -> tuple[WorkPieces, Usage | None]: ...

    def work_day(self, day: str, pieces: list[dict]) -> tuple[WorkDay, Usage | None]: ...

    def work_week(self, week: str, entries: list[dict], todos: list[dict], projects: list[str]) -> tuple[WorkWeek, Usage | None]: ...

    def answer(self, question: str, today: str, memories: list[dict]) -> tuple[AnswerOutput, Usage | None]: ...

    def suggest(self, topics: list[dict]) -> tuple[QuestionsOutput, Usage | None]: ...
