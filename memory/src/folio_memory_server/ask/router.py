"""기억에 물어보기 입구: POST /api/memory/ask, GET /api/memory/ask/suggestions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from folio_memory.redaction import redact
from folio_memory_server.ask import service, suggestions
from folio_memory_server.ask.schemas import AskIn
from folio_memory_server.providers.base import NotConfigured
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import principal, resolve
from folio_memory_server.shared.state import A

router = APIRouter(prefix="/api/memory/ask")


@router.post("")
def ask(r: AskIn, p: Principal = Depends(principal)):
    app, profile = A(), resolve(p, r.profile, None)
    agent, _ = p.tags(None)
    try:
        return service.answer(
            app, account=p.account, profile=profile, reads_shared=p.reads_shared, question=redact(r.question), agent=agent
        )
    except (NotConfigured, ProviderError):  # main.py가 503·502로 답한다
        raise
    except RuntimeError as e:  # 모델이 거절·잘림
        raise HTTPException(502, f"답을 만들지 못했습니다: {e}") from None


@router.get("/suggestions")
def get_suggestions(profile: str | None = None, p: Principal = Depends(principal)):
    app, prof = A(), resolve(p, profile, None)
    return {"profile": prof, "questions": suggestions.questions(app, account=p.account, profile=prof, reads_shared=p.reads_shared)}
