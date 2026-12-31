"""추천 질문: 최근에 바뀐 주제에서 AI가 고른 질문 네 개. 이 프로세스의 메모리에만 두고, 다시 켜면 새로 만든다.

주제가 바뀌었을 때만, 여섯 시간에 한 번까지 새로 만든다. 만들지 못하면 화면에서 추천 질문만 빠진다.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select

from folio_memory_server.ai import status as ai_status
from folio_memory_server.db.models import Episode
from folio_memory_server.pages import service as pages
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App

log = logging.getLogger(__name__)
clock = time.monotonic

QUESTIONS = 4
PAGES = 12  # 질문을 고를 주제 수
KEEP_SECONDS = 6 * 3600
RETRY_SECONDS = 10 * 60  # 실패한 뒤 다시 해 보기까지


@dataclass
class Kept:
    lock: threading.Lock = field(default_factory=threading.Lock)  # 탭 두 개가 함께 열려도 AI는 한 번만 부른다
    topics: list[tuple[str, str]] = field(default_factory=list)
    redacted_at: datetime | None = None
    questions: list[str] = field(default_factory=list)
    next_at: float = 0.0


KEPT: defaultdict[tuple[str, str, bool], Kept] = defaultdict(Kept)


def _last_redaction(app: App, account: str) -> datetime | None:
    with app.db.tx() as s:
        return s.scalar(select(func.max(Episode.redacted_at)).where(Episode.account == account))


def questions(app: App, *, account: str, profile: str, reads_shared: bool) -> list[str]:
    if not app.can_think:
        return []
    kept = KEPT[(account, profile, reads_shared)]
    with kept.lock:
        recent = pages.list_pages(app, account, profile, reads_shared, status="active")[:PAGES]
        topics = [(p["title"], p["summary"]) for p in recent]
        redacted_at = _last_redaction(app, account)
        if redacted_at != kept.redacted_at:  # 가린 문구가 든 질문이 남지 않게 버린다
            kept.topics, kept.questions, kept.next_at, kept.redacted_at = [], [], 0.0, redacted_at
        if not topics:
            return []
        if topics != kept.topics and clock() >= kept.next_at:
            try:
                out, usage = app.llm.suggest([{"title": t, "summary": s} for t, s in topics])
            except RuntimeError as e:  # AI가 거절했거나 닿지 않거나 답이 잘렸다
                log.warning("suggestions not made: %s", type(e).__name__)
                ai_status.note(app, e)
                kept.next_at = clock() + RETRY_SECONDS
                return kept.questions
            with app.db.tx() as s:
                metering.record_usage(s, usage, account, profile)
            kept.topics, kept.next_at = topics, clock() + KEEP_SECONDS
            kept.questions = [q.strip() for q in out.questions if q.strip()][:QUESTIONS]
        return kept.questions
