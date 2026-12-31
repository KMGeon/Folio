"""AI 설정 API (관리자만). server는 이 경로를 로그인한 브라우저에게만 열고 에이전트 토큰에는 닫는다."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from folio_memory_server.ai import service
from folio_memory_server.ai.schemas import AiOut, EmbedIn, KeyIn, LlmIn, ModelsOut, SetupIn
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.providers.registry import LlmChoice, ProviderId
from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import admin
from folio_memory_server.shared.state import A

router = APIRouter(prefix="/api/memory/ai")


def _do(f: Callable[..., Any], *args):
    try:
        return f(A(), *args)
    except service.Refused as e:
        raise HTTPException(409, str(e)) from None
    except ProviderError as e:  # 키가 틀렸거나, 없는 모델이거나, 회사 쪽이 아프다
        raise HTTPException(422, str(e)) from None
    except (RuntimeError, ValueError) as e:  # 답이 잘리거나 모양이 틀렸다
        raise HTTPException(422, f"이 모델은 정리에 쓸 수 없습니다: {str(e)[:200]}") from None


@router.get("", response_model=AiOut)
def get_ai(_: Principal = Depends(admin)):
    return service.view(A())


@router.get("/models/{provider}", response_model=ModelsOut)
def get_models(provider: ProviderId, _: Principal = Depends(admin)):
    return _do(service.models, provider)


@router.post("/check", response_model=AiOut)
def post_check(p: Principal = Depends(admin)):
    _do(service.check, p.account)
    return service.view(A())


@router.put("/keys/{provider}", response_model=AiOut)
def put_key(provider: ProviderId, body: KeyIn, p: Principal = Depends(admin)):
    _do(service.save_key, provider, body.key.get_secret_value(), p.account)
    return service.view(A())


@router.delete("/keys/{provider}", response_model=AiOut)
def delete_key(provider: ProviderId, _: Principal = Depends(admin)):
    _do(service.delete_key, provider)
    return service.view(A())


@router.put("/setup", response_model=AiOut)
def put_setup(body: SetupIn, p: Principal = Depends(admin)):
    keys = {pid: k.get_secret_value() for pid, k in ((body.provider, body.key), ("voyage", body.voyage_key)) if k}
    _do(service.setup, body.provider, keys, p.account)
    return service.view(A())


@router.put("/llm", response_model=AiOut)
def put_llm(body: LlmIn, p: Principal = Depends(admin)):
    choice = LlmChoice(body.provider, body.extract_model, body.dream_provider or body.provider, body.dream_model)
    _do(service.save_llm, choice, p.account)
    return service.view(A())


@router.put("/embed", response_model=AiOut)
def put_embed(body: EmbedIn, p: Principal = Depends(admin)):
    _do(service.save_embed, body.provider, body.model, p.account)
    return service.view(A())
