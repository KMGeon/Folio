"""기억에 물어보기: 찾기 한 번, AI 한 번. 답의 근거는 찾은 기억 가운데 있는 것만 남긴다.

물은 말과 답은 저장하지 않는다. 남는 것은 찾기 기록 한 줄(찾은 말 없이)과 AI 사용량이다.
"""

from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from folio_memory_server.ai import status as ai_status
from folio_memory_server.providers.base import NotConfigured, OutputTruncated
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.search import recalls
from folio_memory_server.search import service as searchmod
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App

TOP_K = 8  # AI가 읽는 기억 수
SOURCES_MAX = 3
NEAR_MAX = 2
SOURCE_CHARS = 300  # 화면에 보일 근거 글의 길이
NUMBERED = re.compile(r"기억 (\d+)번?(?![\d.,]*\s?[개건만%년월일시분초])")  # '기억 2에 따르면'. '기억 3개'나 '기억 5월'은 번호가 아니다


def _day(app: App, iso: str | None) -> str | None:
    return datetime.fromisoformat(iso).astimezone(ZoneInfo(app.settings.timezone)).date().isoformat() if iso else None


def _given(app: App, r: dict) -> dict:
    """AI에 주는 기억 하나. 페이지는 줄인 글이라 그 페이지를 찾게 한 노트도 함께 준다."""
    notes = [{"date": _day(app, n["date"]), "text": n["text"]} for n in r["evidence"]]
    return {"title": r["title"], "date": _day(app, r["date"]), "text": r["text"], "notes": notes}


def _shown(r: dict) -> dict:
    """화면에 보일 기억 하나. 페이지 조각의 머리([종류/이름] 제목, 요약)는 떼고 본문만 싣는다."""
    text = r["text"].split("\n\n", 1)[-1] if r["page"] else r["text"]
    return {
        **{k: r[k] for k in ("id", "source_type", "source_id", "page", "title", "profile", "date")},
        "text": text if len(text) <= SOURCE_CHARS else text[:SOURCE_CHARS] + "…",
    }


def _ask_model(app: App, account: str, profile: str, question: str, rows: list[dict]):
    today = datetime.now(ZoneInfo(app.settings.timezone)).date().isoformat()
    try:
        out, usage = app.llm.answer(question, today, [_given(app, r) for r in rows])
    except OutputTruncated as e:
        with app.db.tx() as s:
            metering.record_usage(s, e.usage, account, profile)
        raise
    except ProviderError as e:
        ai_status.note(app, e)
        raise
    with app.db.tx() as s:
        metering.record_usage(s, usage, account, profile)
    return out


def _real(rows: list[dict], numbers: list[int]) -> list[dict]:
    """AI가 고른 번호 가운데 실제로 준 기억만, 고른 순서대로 한 번씩."""
    return [rows[n - 1] for n in dict.fromkeys(numbers) if 1 <= n <= len(rows)]


def _named(rows: list[dict], text: str) -> str:
    """AI에게 준 번호는 화면에 없다. 글 속의 '기억 2'를 그 기억의 제목으로 바꾼다."""

    def name(m: re.Match) -> str:
        n = int(m[1])
        if not 1 <= n <= len(rows):
            return m[0]
        title = rows[n - 1]["title"]
        return f"'{title}'" if title else "노트"

    return NUMBERED.sub(name, text.strip())


def answer(app: App, *, account: str, profile: str, reads_shared: bool, question: str, agent: str | None) -> dict:
    if not app.can_think:  # 찾기에 돈을 쓰기 전에 멈춘다
        raise NotConfigured("답할 AI가 설정되지 않았습니다. 관리자가 설정 화면에서 회사와 모델을 골라야 합니다")
    found = searchmod.search(app, account=account, profiles=[profile], include_shared=reads_shared, query=question, top_k=TOP_K)
    rows, took = found["results"], found["timing_ms"]["total"]
    recalls.record(app, account=account, profile=profile, agent=agent, tool=None, auto=False, hits=len(rows), took_ms=took)
    out = _ask_model(app, account, profile, question, rows) if rows else None
    picked = _real(rows, out.sources)[:SOURCES_MAX] if out else []
    known = bool(out and out.found and out.answer.strip() and picked)
    near = [r for r in _real(rows, out.near) if r["page"]][:NEAR_MAX] if out and not known else []
    return {
        "profile": profile,
        "found": known,
        "answer": _named(rows, out.answer) if out and known else "",
        "detail": _named(rows, out.detail) if out and known else "",
        "sources": [_shown(r) for r in picked] if known else [],
        "near": [_shown(r) for r in near],
    }
