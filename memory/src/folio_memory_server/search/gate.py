"""주입 기준 판정: 검색 결과 하나가 요청의 `min_score`를 넘는지 정한다. DB도 모델도 부르지 않는다.

`score`는 두 가지 값이다. 재정렬 모델이 준 점수는 관련도라 숫자로 견준다. 순위로 만든 값은 관련이 없어도
높게 나오므로(뜻 검색 1~21위는 0.67~0.50, 낱말로만 걸리면 정확히 맞아도 0.33) 숫자로 견주지 않고,
뜻이 가까운 정도(기준을 설정한 서버만)와 질문 낱말이 결과의 글에 들어 있는 정도로 판정한다.
낱말 규칙의 숫자는 흐름 평가(scripts/flow_eval.py)의 지어낸 자료로 후보를 견줘 골랐다 (docs/PERFORMANCE.md "흐름 평가").

근거로 판정하는 것은 재정렬 모델이 답하지 못한 요청뿐이다. 답한 요청은 재정렬에 넘기지 않은 뒤쪽 결과(순위 값)까지
숫자로만 견준다: 검색(search)이 그런 요청을 gate="score"로 넘긴다. 뒤쪽을 낱말로 넣으면 재정렬 모델이 떨어뜨린 것보다 뒤에 있던 것이 들어간다.

낱말은 질문의 앞 QUESTION_WORDS개에서 센다. 후보 검색이 쓰는 앞 8개(search._terms)와 따로다: 긴 질문은 뜻 있는 낱말이
군말 뒤에 오는데, 8개만 보면 그런 질문에는 아무것도 넣지 못한다. 낱말 끝은 한글일 때만 뗀다 (한국어 조사·어미).
영어 낱말까지 떼면 두 글자만 남은 것(the → th)이 아무 글에나 맞는다.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

QUESTION_WORDS = 64  # 판정에 쓰는 질문 낱말 수
WORD_CHARS = 2  # 한 글자 낱말은 세지 않는다 (후보 검색과 같다)
ENDING_CHARS = 2  # 낱말 끝에서 떼어 보는 한글 글자 수: 조사·어미 ("타임아웃이", "배포한다")
STEM_CHARS = 2  # 떼고도 남아야 하는 글자 수. 한 글자는 아무 글에나 들어 있다
WORD_HITS = 2  # 낱말 하나는 우연히도 겹친다
WORD_SHARE = 3  # 맞은 낱말이 질문 낱말의 3분의 1 이상
SHARE_OF = 8  # 질문 낱말이 이보다 많아도 이 수의 3분의 1(셋)이 맞으면 된다: 긴 질문은 군말이 많다
CORE_CHARS = 3

_CORE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-/]*[A-Za-z0-9]")
_LETTER = re.compile(r"[A-Za-z]")
# 식별자의 생김새: 숫자가 섞였다 · 글자와 숫자 사이를 _ . - / 로 이었다 · 소문자 뒤에 대문자가 온다
_SHAPES = (re.compile(r"[0-9]"), re.compile(r"[A-Za-z0-9][_.\-/][A-Za-z0-9]"), re.compile(r"[a-z][A-Z]"))


@dataclass(frozen=True)
class Question:
    """질문에서 판정에 쓰는 것."""

    words: tuple[str, ...]  # 소문자 낱말
    cores: tuple[str, ...]  # 그 낱말들에 든 식별자 몸통 (소문자)


def question_of(written: Iterable[str]) -> Question:
    """질문에 적힌 낱말(순서대로, 대소문자 그대로)에서 판정에 쓸 것을 고른다: 두 글자 이상, 겹치지 않게, 앞에서 QUESTION_WORDS개."""
    words: dict[str, None] = {}
    cores: dict[str, None] = {}
    for w in written:
        low = w.lower()
        if len(low) < WORD_CHARS or low in words:
            continue
        if len(words) == QUESTION_WORDS:
            break
        words[low] = None
        cores.update(dict.fromkeys(identifier_cores(w)))
    return Question(tuple(words), tuple(cores))


def matched_form(term: str, text: str) -> str | None:
    """낱말이 글에 맞은 모양. 글에 그대로 없으면 끝의 한글을 한두 글자 뗀 것으로 다시 본다 ("타임아웃이" → "타임아웃").

    term과 text는 소문자다.
    """
    form = term
    for _ in range(ENDING_CHARS + 1):
        if len(form) < STEM_CHARS:
            break
        if form in text:
            return form
        if not "가" <= form[-1] <= "힣":
            break
        form = form[:-1]
    return None


def word_hits(terms: Sequence[str], text: str) -> int:
    """글에 맞은 질문 낱말 수. 같은 모양으로 맞은 낱말은 한 번만 센다 ("화면을"과 "화면과"가 둘 다 "화면"으로 맞으면 1개)."""
    return len({form for t in terms if (form := matched_form(t, text))})


def identifier_cores(word: str) -> list[str]:
    """낱말에서 오류 코드·설정 이름·파일 경로처럼 생긴 ASCII 몸통을 소문자로 뽑는다 (`XQ-9931은` → `xq-9931`).

    이런 이름은 하나만 맞아도 같은 것을 가리킨다. 숫자뿐인 것(`8080`, `2026-12-27`)은 아니다: 숫자와 날짜는 어느 글에나 흔하다.
    생김새는 질문에 적힌 대소문자로 본다: 소문자로 바꾼 뒤에는 `VoyageReranker`를 평범한 낱말과 가릴 수 없다.
    """
    cores = []
    for core in _CORE.findall(word):
        if len(core) >= CORE_CHARS and _LETTER.search(core) and any(shape.search(core) for shape in _SHAPES):
            cores.append(core.lower())
    return cores


def passes(
    result: Mapping[str, Any],
    *,
    min_score: float,
    gate: str = "auto",
    min_similarity: float | None = None,
    identifier_hit: bool = False,
) -> bool:
    """결과 하나를 통과시킬지. result는 응답에 싣는 칸 그대로다 (score, score_kind, similarity, keyword_hits, keyword_terms).

    identifier_hit: 질문에 식별자 몸통이 있고 그 가운데 하나라도 이 결과의 글에 들어 있다.
    """
    if min_score <= 0:
        return True
    if gate == "score" or result["score_kind"] != "rank":
        return result["score"] >= min_score
    near = result["similarity"]
    if min_similarity is not None and near is not None and near >= min_similarity:
        return True
    hits, terms = result["keyword_hits"], result["keyword_terms"]
    return identifier_hit or (hits >= WORD_HITS and WORD_SHARE * hits >= min(terms, SHARE_OF))
