from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from folio_server.accounts import service
from folio_server.accounts.schemas import AccountOut
from folio_server.auth.deps import session_principal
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
    return {"id": row.id, "handle": row.handle, "role": row.role}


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
