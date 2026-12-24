from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from folio_server.accounts import service
from folio_server.accounts.schemas import AccountOut
from folio_server.auth.deps import session_principal
from folio_server.auth.password_router import Handle, NewPassword, password_on
from folio_server.auth.principal import Principal
from folio_server.auth.rbac import permits
from folio_server.shared.errors import StoreUnavailable

router = APIRouter(prefix="/api/accounts")


def master(p: Principal = Depends(session_principal)) -> Principal:
    if not permits(p.role, "accounts:manage"):
        raise HTTPException(403, "마스터만 계정 권한을 관리할 수 있습니다")
    return p


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["admin", "member"]


def _public(row) -> dict:
    return {"id": row.id, "handle": row.handle, "role": row.role, "disabled": row.disabled, "has_password": row.has_password}


class NewAccount(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    handle: Handle
    password: NewPassword
    role: Literal["admin", "member"] = "member"


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    password: NewPassword


class DisabledChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    disabled: bool


@router.get("", response_model=list[AccountOut])
async def list_accounts(request: Request, response: Response, _: Principal = Depends(master)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return [_public(row) for row in await service.list_accounts(request.app.state.db)]
    except StoreUnavailable:
        raise HTTPException(503, "인증 서버에 연결할 수 없습니다") from None


@router.patch("/{account_id}/role", response_model=AccountOut)
async def change_role(
    account_id: UUID,
    body: RoleChange,
    request: Request,
    response: Response,
    actor: Principal = Depends(master),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        account = await service.change_role(request.app.state.db, actor.account_id, str(account_id), body.role)
    except StoreUnavailable:
        raise HTTPException(503, "인증 서버에 연결할 수 없습니다") from None
    if account is None:
        raise HTTPException(409, "계정을 찾을 수 없거나 변경할 수 없는 역할입니다")
    # Other workers refresh within TOKEN_CACHE_TTL; sessions always re-read roles.
    request.app.state.token_auth.clear_permissions()
    return _public(account)


@router.post("", status_code=201, response_model=AccountOut, dependencies=[Depends(password_on)])
async def create_account(body: NewAccount, request: Request, response: Response, _: Principal = Depends(master)):
    response.headers["Cache-Control"] = "no-store"
    hashed = await request.app.state.passwords.hash(body.password.get_secret_value())
    try:
        account = await service.create_with_password(request.app.state.db, body.handle, hashed, body.role)
    except StoreUnavailable:
        raise HTTPException(503, "인증 서버에 연결할 수 없습니다") from None
    if account is None:
        raise HTTPException(409, "이미 쓰는 아이디입니다")
    return _public(account)


@router.put("/{account_id}/password", response_model=AccountOut, dependencies=[Depends(password_on)])
async def reset_password(account_id: UUID, body: PasswordReset, request: Request, response: Response, _: Principal = Depends(master)):
    response.headers["Cache-Control"] = "no-store"
    hashed = await request.app.state.passwords.hash(body.password.get_secret_value())
    try:
        account = await service.reset_password(request.app.state.db, str(account_id), hashed)
    except StoreUnavailable:
        raise HTTPException(503, "인증 서버에 연결할 수 없습니다") from None
    if account is None:
        raise HTTPException(409, "계정이 없거나 여기서 바꿀 수 없는 계정입니다")
    return _public(account)


@router.patch("/{account_id}/disabled", response_model=AccountOut)
async def change_disabled(account_id: UUID, body: DisabledChange, request: Request, response: Response, _: Principal = Depends(master)):
    response.headers["Cache-Control"] = "no-store"
    try:
        account = await service.set_disabled(request.app.state.db, str(account_id), body.disabled)
    except StoreUnavailable:
        raise HTTPException(503, "인증 서버에 연결할 수 없습니다") from None
    if account is None:
        raise HTTPException(409, "계정이 없거나 정지할 수 없는 계정입니다")
    request.app.state.token_auth.clear_permissions()  # other copies follow within TOKEN_CACHE_TTL
    return _public(account)
