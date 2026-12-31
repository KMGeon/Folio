"""인증과 profile 결정 의존성."""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException, Request

from folio_memory_server.shared import profile as profmod
from folio_memory_server.shared.auth import Principal, ServiceAuthError, authenticate, authenticate_service
from folio_memory_server.shared.state import A


def principal(
    request: Request,
    x_api_key: str | None = Header(None),
    authorization: str | None = Header(None),
    x_folio_service_key: str | None = Header(None),
) -> Principal:
    """서비스 키(server → memory)가 있으면 그 방식만, 없으면 memory 키 (memory만 따로 띄울 때와 시험). X-Folio-* 머리글은 서비스 키 없이는 무시."""
    if x_folio_service_key is not None:
        try:
            return authenticate_service(A().settings, x_folio_service_key, request.headers)
        except ServiceAuthError as e:
            raise HTTPException(401, str(e)) from None
    raw = x_api_key or (authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None)
    p = authenticate(A().db, A().settings, raw)
    if not p:
        raise HTTPException(401, "invalid api key")
    return p


def admin(p: Principal = Depends(principal)) -> Principal:
    if not p.admin:
        raise HTTPException(403, "admin only")
    return p


def resolve(p: Principal, requested: str | None, repo: str | None) -> str:
    try:
        return profmod.resolve(p.profile, requested, repo, A().settings.work_repo_patterns)
    except profmod.ProfileError as e:
        raise HTTPException(422, str(e)) from e
