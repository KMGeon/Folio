"""The sign-in cookies. `Secure` follows FOLIO_PUBLIC_URL: a browser throws a Secure cookie away on plain http."""

from __future__ import annotations

from fastapi import Request, Response

from folio_server.auth.session import COOKIE


def is_secure(request: Request) -> bool:
    return request.app.state.settings.public_url.startswith("https://")


def set_cookie(request: Request, resp: Response, name: str, value: str, *, path: str, max_age: float) -> None:
    resp.set_cookie(name, value, max_age=int(max_age), path=path, secure=is_secure(request), httponly=True, samesite="lax")


def drop_cookie(request: Request, resp: Response, name: str, *, path: str) -> None:
    resp.delete_cookie(name, path=path, secure=is_secure(request), httponly=True, samesite="lax")


def set_session(request: Request, resp: Response, raw: str) -> None:
    set_cookie(request, resp, COOKIE, raw, path="/", max_age=request.app.state.session_auth.lifetime.total_seconds())
