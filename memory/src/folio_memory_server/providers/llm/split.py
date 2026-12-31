"""노트 뽑기와 페이지 정리를 서로 다른 회사에 맡긴다. 하루 요약, 한 일 정리, 물음에 답하기는 노트 뽑기 쪽이 한다."""

from __future__ import annotations

from ..base import Usage
from .prompting import PromptLLM


class SplitLLM:
    def __init__(self, extractor: PromptLLM, dreamer: PromptLLM):
        self._extractor, self._dreamer = extractor, dreamer
        self.extract_model, self.dream_model = extractor.extract_model, dreamer.dream_model
        self.extract, self.standup = extractor.extract, extractor.standup
        self.work_pieces, self.work_day, self.work_week = extractor.work_pieces, extractor.work_day, extractor.work_week
        self.answer, self.suggest = extractor.answer, extractor.suggest
        self.dream, self.review, self.seed_profile = dreamer.dream, dreamer.review, dreamer.seed_profile

    @property
    def language(self) -> str:
        return self._extractor.language

    @language.setter
    def language(self, value: str) -> None:
        self._extractor.language = self._dreamer.language = value

    def check(self) -> list[Usage]:
        return self._extractor.check(("extract",)) + self._dreamer.check(("dream",))
