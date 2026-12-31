import uuid
from dataclasses import asdict
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints, field_validator, model_validator

from folio_server.agents import service as agents
from folio_server.agents.names import checked_name
from folio_server.auth import repo
from folio_server.auth.deps import account_owner
from folio_server.auth.principal import Principal
from folio_server.auth.rbac import permits
from folio_server.auth.schemas import CreatedToken, TokenInfo
from folio_server.auth.tokens import (
    DEFAULT_SCOPES,
    SCOPE_JOBS_REPORT,
    SCOPE_MEMORY,
    generate_token,
    hash_token,
    normalize_scopes,
    token_prefix,
)
from folio_server.shared.errors import StoreUnavailable

router = APIRouter()
_NO_STORE = {"Cache-Control": "no-store"}
_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
_Profile = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")]


class CreateToken(BaseModel):
    name: _Name
    # 고정: 적으면 이 토큰은 그 에이전트 이름으로만 쓴다.
    agent: Annotated[str | None, StringConstraints(strip_whitespace=True)] = None
    scopes: list[Literal["memory", "jobs:report"]] | None = None
    # memory 키와 같은 뜻: 잠근 profile (없으면 잠그지 않음), 공유 profile 읽기, 브리프 넣기.
    profile: _Profile | None = None
    reads_shared: bool = True
    inject_briefs: bool = True

    @field_validator("agent")
    @classmethod
    def _blank_agent_is_none(cls, v: str | None) -> str | None:
        return checked_name(v) if v else None

    @field_validator("profile", mode="before")
    @classmethod
    def _blank_profile_is_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("scopes")
    @classmethod
    def _at_least_one_scope(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and not v:
            raise ValueError("권한을 하나 이상 골라야 합니다")
        return v

    @model_validator(mode="after")
    def _only_memory_tokens_are_pinned(self) -> Self:
        if self.agent and self.scopes is not None and SCOPE_MEMORY not in self.scopes:
            raise ValueError("작업 보고만 하는 토큰에는 에이전트를 고정할 수 없습니다. 에이전트 이름은 기억과 우편함에서만 씁니다")
        return self


def _public(info: dict) -> dict:
    return {**info, "scopes": list(info["scopes"])}


def _unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="인증 서버에 연결할 수 없습니다")


@router.get("/api/tokens", response_model=list[TokenInfo])
async def list_tokens(request: Request, response: Response, p: Principal = Depends(account_owner)) -> list[dict]:
    response.headers.update(_NO_STORE)
    try:
        async with request.app.state.db.tx() as s:
            rows = await repo.list_tokens(s, p.account_id)
    except StoreUnavailable:
        raise _unavailable() from None
    return [_public(asdict(r)) for r in rows]


@router.post("/api/tokens", status_code=201, response_model=CreatedToken)
async def create_token(body: CreateToken, request: Request, response: Response, p: Principal = Depends(account_owner)) -> dict:
    response.headers.update(_NO_STORE)
    raw = generate_token()
    scopes = normalize_scopes(body.scopes) if body.scopes else DEFAULT_SCOPES
    if SCOPE_JOBS_REPORT in scopes and not permits(p.role, "system:manage"):
        raise HTTPException(status_code=403, detail="작업 보고 토큰은 관리자만 만들 수 있습니다")
    try:
        async with request.app.state.db.tx() as s:
            info = await repo.create_token(
                s,
                p.account_id,
                name=body.name,
                agent=body.agent,
                prefix=token_prefix(raw),
                token_hash=hash_token(raw),
                scopes=scopes,
                profile=body.profile,
                reads_shared=body.reads_shared,
                inject_briefs=body.inject_briefs,
            )
            if body.agent:
                await agents.pin(s, p.account_id, body.agent)
    except agents.AgentRetired:
        raise HTTPException(status_code=409, detail=f"'{body.agent}'은(는) 꺼 둔 에이전트입니다. 먼저 다시 켜 주세요") from None
    except StoreUnavailable:
        raise _unavailable() from None
    request.app.state.token_auth.forget_negative(hash_token(raw))
    return {**_public(asdict(info)), "token": raw}


@router.delete("/api/tokens/{token_id}", status_code=204)
async def revoke_token(token_id: str, request: Request, p: Principal = Depends(account_owner)) -> Response:
    not_found = HTTPException(status_code=404, detail="토큰을 찾을 수 없습니다", headers=_NO_STORE)
    try:
        canonical = uuid.UUID(token_id)
    except ValueError:
        raise not_found from None
    try:
        async with request.app.state.db.tx() as s:
            token_hash = await repo.revoke_token(s, p.account_id, canonical)
    except StoreUnavailable:
        raise _unavailable() from None
    if token_hash is None:
        raise not_found
    request.app.state.token_auth.evict(token_hash)
    return Response(status_code=204, headers=_NO_STORE)
