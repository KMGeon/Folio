"""아직 고르지 않은 모델 자리. 가짜로 대신하지 않고, 부르면 NotConfigured로 멈춘다."""

from __future__ import annotations

from .base import NotConfigured


class MissingLLM:
    """정리용 모델이 없다. 가짜로 대신하지 않는다: 한 번 잘못 뽑은 노트는 나중에 키를 넣어도 다시 뽑지 않는다."""

    extract_model = dream_model = ""

    def _stop(self, *_a, **_kw):
        raise NotConfigured("정리용 AI가 설정되지 않았습니다. 관리자가 설정 화면에서 회사와 모델을 골라야 합니다")

    extract = dream = review = seed_profile = standup = work_pieces = work_day = work_week = answer = suggest = _stop


class MissingEmbedder:
    model = ""

    def embed(self, texts: list[str], input_type: str):
        raise NotConfigured("검색용 AI가 설정되지 않았습니다. 관리자가 설정 화면에서 회사와 모델을 골라야 합니다")
