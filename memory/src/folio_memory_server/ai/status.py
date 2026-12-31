"""회사마다 마지막 답이 무엇이었나: 답했다, 잔액이 없다, 키를 거절했다, 한도를 넘었다, 닿지 않는다.

답을 받은 때는 사용량 기록(memory_usage)에 이미 있다. 여기서는 거절만 회사마다 한 줄 적고, 둘 가운데 나중 것이 지금 상태다.
그래서 묻기만 하는 요청을 때마다 보내지 않아도, Folio가 평소에 하는 일이 곧 점검이 된다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from folio_memory_server.db.models import AiKey, AiRefusal, UsageRow
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.providers.registry import PROVIDERS
from folio_memory_server.shared.app import App

FRESH = timedelta(days=7)  # 이보다 오래된 답으로는 지금도 된다고 말하지 않는다


@dataclass(frozen=True)
class Status:
    state: str  # "ok" | http.Reason | "other"
    at: datetime


def note(app: App, e: Exception) -> None:
    """일하다 회사에 거절당했으면 적는다. 요청이 틀렸다는 답(reason 없음)은 회사의 상태가 아니다."""
    if isinstance(e, ProviderError) and e.reason and e.provider in PROVIDERS:
        with app.db.tx() as s:
            refused(s, e.provider, e.reason)


def refused(s: Session, provider: str, reason: str) -> None:
    values = {"reason": reason, "refused_at": func.now()}
    s.execute(insert(AiRefusal).values(provider=provider, **values).on_conflict_do_update(index_elements=[AiRefusal.provider], set_=values))


def forget(s: Session, provider: str) -> None:
    """키가 바뀌었다. 앞 키가 거절당한 일은 새 키의 상태가 아니다."""
    s.execute(delete(AiRefusal).where(AiRefusal.provider == provider))


def load(s: Session) -> dict[str, Status]:
    """아직 한 번도 부르지 않은 회사는 없다."""
    used = UsageRow
    answered = s.execute(
        select(used.provider, func.max(used.created_at))
        .outerjoin(AiKey, AiKey.provider == used.provider)
        .where(
            used.created_at > func.now() - FRESH,
            or_(AiKey.updated_at.is_(None), used.created_at >= AiKey.updated_at),  # 앞 키로 받은 답은 세지 않는다
            or_(used.purpose != "rerank", used.input_tokens > 0),  # 0.23.0까지는 거절당한 재정렬도 토큰 0으로 적었다
        )
        .group_by(used.provider)
    )
    out = {provider: Status("ok", at) for provider, at in answered}
    for r in s.scalars(select(AiRefusal)):
        if r.provider not in out or r.refused_at > out[r.provider].at:
            out[r.provider] = Status(r.reason, r.refused_at)
    return out
