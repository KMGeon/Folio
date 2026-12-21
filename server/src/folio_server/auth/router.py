"""Sign-in with Google, sign-out and who am I (CONTRACTS 5장)."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from folio_server.accounts import service as accounts
from folio_server.auth import repo
from folio_server.auth.deps import same_origin, session_principal
from folio_server.auth.google import GoogleOAuth, LoginFailed, new_verifier
from folio_server.auth.principal import Principal
from folio_server.auth.schemas import Me
from folio_server.auth.session import COOKIE
from folio_server.shared.errors import StoreUnavailable

router = APIRouter()
logger = logging.getLogger(__name__)

STATE_COOKIE = "folio_login_state"
STATE_TTL = timedelta(minutes=10)
_NO_STORE = {"Cache-Control": "no-store"}


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def safe_next(value: str | None) -> str:
    """Only a path on folio itself: "/x", never "//host", "/\\host" or a full address."""
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    if any(ord(c) < 0x20 for c in value) or len(value) > 500:
        return "/"
    return value


def _google(request: Request) -> GoogleOAuth:
    google: GoogleOAuth = request.app.state.google
    if not google.configured:
        raise HTTPException(status_code=503, detail="Google 로그인이 설정되지 않았습니다")
    return google


def _back_to_login(request: Request, reason: str) -> RedirectResponse:
    resp = RedirectResponse(f"{request.app.state.settings.public_url}/login?error={reason}", status_code=302, headers=_NO_STORE)
    resp.delete_cookie(STATE_COOKIE, path="/api/auth", secure=True, httponly=True, samesite="lax")
    return resp


@router.get("/api/auth/google/start")
async def google_start(request: Request, next: str | None = None) -> Response:
    google = _google(request)
    state, verifier, nonce = secrets.token_urlsafe(32), new_verifier(), secrets.token_urlsafe(16)
    now = datetime.now(UTC)
    try:
        async with request.app.state.db.tx() as s:
            await repo.put_state(s, _hash(state), verifier, nonce, safe_next(next), now + STATE_TTL)
    except StoreUnavailable:
        raise HTTPException(status_code=503, detail="인증 서버에 연결할 수 없습니다") from None
    resp = RedirectResponse(google.authorize_url(state, verifier, nonce), status_code=302, headers=_NO_STORE)
    # Binds the flow to this browser: a callback carrying someone else's state is refused.
    resp.set_cookie(
        STATE_COOKIE, state, max_age=int(STATE_TTL.total_seconds()), path="/api/auth", secure=True, httponly=True, samesite="lax"
    )
    return resp


@router.get("/api/auth/google/callback")
async def google_callback(request: Request, state: str = "", code: str = "", error: str = "") -> Response:
    google = _google(request)
    if error:
        return _back_to_login(request, "cancelled")
    cookie_state = request.cookies.get(STATE_COOKIE, "")
    if not state or not code or not secrets.compare_digest(state, cookie_state):
        return _back_to_login(request, "state")
    now = datetime.now(UTC)
    try:
        async with request.app.state.db.tx() as s:
            flow = await repo.take_state(s, _hash(state), now)
    except StoreUnavailable:
        raise HTTPException(status_code=503, detail="인증 서버에 연결할 수 없습니다") from None
    if flow is None:
        return _back_to_login(request, "expired")
    try:
        who = await google.identity(code, flow.verifier, flow.nonce)
    except LoginFailed as e:
        logger.warning("google_login_failed reason=%s", e)
        return _back_to_login(request, "google")
    settings = request.app.state.settings
    try:
        account = await accounts.for_google(
            request.app.state.db, sub=who.sub, email=who.email, picture=who.picture, allowed=settings.allowed_emails()
        )
        raw = await request.app.state.session_auth.create(account.id)
    except accounts.NotAllowed:
        logger.warning("google_login_not_allowed")
        return _back_to_login(request, "not_allowed")
    except StoreUnavailable:
        raise HTTPException(status_code=503, detail="인증 서버에 연결할 수 없습니다") from None
    resp = RedirectResponse(settings.public_url + safe_next(flow.next_path), status_code=302, headers=_NO_STORE)
    resp.delete_cookie(STATE_COOKIE, path="/api/auth", secure=True, httponly=True, samesite="lax")
    resp.set_cookie(
        COOKIE,
        raw,
        max_age=int(request.app.state.session_auth.lifetime.total_seconds()),
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )
    return resp


@router.post("/api/auth/logout", status_code=204)
async def logout(request: Request) -> Response:
    """Ends the session even when it is already gone; only a cross-site request is refused."""
    if not same_origin(request):
        raise HTTPException(status_code=403, detail="다른 사이트에서 온 요청은 받지 않습니다")
    try:
        await request.app.state.session_auth.destroy(request.cookies.get(COOKIE))
    except StoreUnavailable:
        raise HTTPException(status_code=503, detail="인증 서버에 연결할 수 없습니다") from None
    resp = Response(status_code=204, headers=_NO_STORE)
    resp.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return resp


@router.get("/api/me", response_model=Me)
async def me(response: Response, p: Principal = Depends(session_principal)) -> dict:
    response.headers.update(_NO_STORE)
    return {"account_id": p.account_id, "handle": p.handle, "role": p.role, "email": p.email, "picture_url": p.picture_url}
