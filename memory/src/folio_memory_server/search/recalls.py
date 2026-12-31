"""찾기 기록 (memory_recalls): 누가, 어떤 도구로, 저절로 찾았는지, 몇 개 나왔는지. 찾은 말과 찾은 기억은 적지 않는다."""

from __future__ import annotations

import logging

from sqlalchemy import insert
from sqlalchemy.exc import SQLAlchemyError

from folio_memory_server.db.models import Recall
from folio_memory_server.shared.app import App

log = logging.getLogger(__name__)


def record(app: App, *, account: str, profile: str, agent: str | None, tool: str | None, auto: bool, hits: int, took_ms: float) -> None:
    """찾은 뒤에 한 줄을 남긴다. 남기지 못해도 찾기는 그대로 답한다."""
    row = dict(account=account, profile=profile, agent=agent, tool=tool, auto=auto, hits=hits, took_ms=round(took_ms))
    try:
        with app.db.tx() as s:
            s.execute(insert(Recall).values(**row))
    except SQLAlchemyError as e:
        log.warning("recall not recorded: %s", type(e).__name__)
