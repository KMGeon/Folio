"""Sign-in with a name and a password: only while Google sign-in is not set up.

`POST /api/auth/setup` makes the first account (the master) and needs FOLIO_SETUP_CODE, so whoever
reaches a fresh server first cannot take it over. It stops working once an account exists.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, SecretStr, StringConstraints

from folio_server.accounts import service as accounts
from folio_server.auth import throttle
from folio_server.auth.cookies import set_session
from folio_server.auth.deps import account_owner, same_origin
from folio_server.auth.passwords import MAX_LENGTH, MIN_LENGTH
from folio_server.auth.principal import Principal
from folio_server.auth.schemas import LoginMethods
from folio_server.auth.session import COOKIE, session_hash
from folio_server.shared.errors import StoreUnavailable

router = APIRouter()
_NO_STORE = {"Cache-Control": "no-store"}

Handle = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9]{2,32}$")]
NewPassword = Annotated[SecretStr, StringConstraints(min_length=MIN_LENGTH, max_length=MAX_LENGTH)]
AnyPassword = Annotated[SecretStr, StringConstraints(min_length=1, max_length=MAX_LENGTH)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)  # and main.refused_body keeps it out of the answer


class Login(_Body):
    handle: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=64)]
    password: AnyPassword


class Setup(_Body):
    code: Annotated[SecretStr, StringConstraints(max_length=200)]
    handle: Handle
    password: NewPassword


class ChangePassword(_Body):
    current: AnyPassword
    new: NewPassword


def _unavailable() -> HTTPException:
    return HTTPException(503, "인증 서버에 연결할 수 없습니다")


def password_on(request: Request) -> None:
    if request.app.state.google.configured:
        raise HTTPException(404, "이 서버는 Google 로그인을 씁니다")


def from_own_page(request: Request) -> None:
    if not same_origin(request):
        raise HTTPException(403, "다른 사이트에서 온 요청은 받지 않습니다. 접속한 주소가 FOLIO_PUBLIC_URL과 같은지 확인하세요")


def _address(request: Request) -> throttle.Limit:
    return throttle.per_ip(request.client.host if request.client else None)


async def _count(request: Request, keys: list[throttle.Limit]) -> None:
    async with request.app.state.db.tx() as s:
        wait = await throttle.attempt(s, keys, datetime.now(UTC))
    if wait is not None:
        raise HTTPException(429, f"너무 여러 번 틀렸습니다. {wait}초 뒤 다시 시도해 주세요", headers={"Retry-After": str(wait)})


async def _signed_in(request: Request, account_id: str) -> Response:
    resp = Response(status_code=204, headers=_NO_STORE)
    set_session(request, resp, await request.app.state.session_auth.create(account_id))
    return resp


@router.get("/api/auth/methods", response_model=LoginMethods)
async def methods(request: Request, response: Response) -> dict:
    """What the sign-in screen shows."""
    response.headers.update(_NO_STORE)
    google = request.app.state.google.configured
    try:
        setup = not google and not await accounts.any_account(request.app.state.db)
    except StoreUnavailable:
        raise _unavailable() from None
    return {"google": google, "password": not google, "setup_required": setup}


@router.post("/api/auth/setup", status_code=204, dependencies=[Depends(password_on), Depends(from_own_page)])
async def setup(body: Setup, request: Request) -> Response:
    expected = request.app.state.settings.folio_setup_code.get_secret_value()
    if not expected:
        raise HTTPException(503, "FOLIO_SETUP_CODE가 없습니다. 서버 설정에 넣고 다시 시작해 주세요")
    keys = [_address(request)]
    try:
        await _count(request, keys)
        if not secrets.compare_digest(body.code.get_secret_value().strip().encode(), expected.encode()):
            raise HTTPException(403, "설치 코드가 맞지 않습니다")
        hashed = await request.app.state.passwords.hash(body.password.get_secret_value())
        account = await accounts.create_first(request.app.state.db, body.handle, hashed)
        if account is None:
            raise HTTPException(409, "이미 관리자가 있습니다. 로그인해 주세요")
        async with request.app.state.db.tx() as s:
            await throttle.clear(s, keys)
        return await _signed_in(request, account.id)
    except StoreUnavailable:
        raise _unavailable() from None


@router.post("/api/auth/password/login", status_code=204, dependencies=[Depends(password_on), Depends(from_own_page)])
async def login(body: Login, request: Request) -> Response:
    db, passwords = request.app.state.db, request.app.state.passwords
    keys = [_address(request), throttle.per_user(body.handle)]
    try:
        await _count(request, keys)
        account_id, stored = await accounts.password_of(db, body.handle)
        password = body.password.get_secret_value()
        if not await passwords.verify(stored, password) or account_id is None or stored is None:
            raise HTTPException(401, "아이디나 비밀번호가 맞지 않습니다", headers=_NO_STORE)
        if passwords.outdated(stored):
            renewed = await passwords.hash(password)
            await accounts.rehash(db, account_id, stored, renewed)
            stored = renewed
        async with db.tx() as s:
            await throttle.clear(s, keys)
        resp = await _signed_in(request, account_id)
        # A reset or a stop that landed while the password was being checked ends the new session too.
        if await accounts.password_of(db, body.handle) != (account_id, stored):
            await accounts.sign_out(db, account_id)
            raise HTTPException(401, "아이디나 비밀번호가 맞지 않습니다", headers=_NO_STORE)
        return resp
    except StoreUnavailable:
        raise _unavailable() from None


@router.post("/api/auth/password", status_code=204, dependencies=[Depends(password_on)])
async def change_password(body: ChangePassword, request: Request, p: Principal = Depends(account_owner)) -> Response:
    """The signed-in account's own password. Every other browser is signed out."""
    db, passwords = request.app.state.db, request.app.state.passwords
    keys = [_address(request), throttle.per_user(p.handle)]
    try:
        await _count(request, keys)
        _, stored = await accounts.password_of(db, p.handle)
        # 400, not 401: the session is fine, only the typed password is wrong.
        if not await passwords.verify(stored, body.current.get_secret_value()):
            raise HTTPException(400, "지금 비밀번호가 맞지 않습니다")
        hashed = await passwords.hash(body.new.get_secret_value())
        await accounts.set_password(db, p.account_id, hashed, keep_session=session_hash(request.cookies.get(COOKIE, "").strip()))
        async with db.tx() as s:
            await throttle.clear(s, keys)
    except StoreUnavailable:
        raise _unavailable() from None
    return Response(status_code=204, headers=_NO_STORE)
