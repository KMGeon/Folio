"""Google sign-in: OpenID Connect authorization code flow with PKCE (S256), done by the server.

https://developers.google.com/identity/openid-connect/openid-connect
The id_token comes straight from Google's token endpoint over TLS; it is still checked in full
(signature against Google's JWKS, iss, aud, exp, nonce, email_verified).
"""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
SCOPE = "openid email profile"
TIMEOUT = 10.0
JWKS_TTL = 3600.0
UNKNOWN_KID_COOLDOWN = 60.0
CLOCK_LEEWAY = 30


class LoginFailed(Exception):
    """Google did not vouch for this sign-in. The message is for the log, never the browser."""


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    # The `picture` claim of the `profile` scope: an https address of the account's photo, or None.
    picture: str | None = None


def _picture(value: object) -> str | None:
    """Only an https address is kept: the web puts it in an <img src>."""
    if isinstance(value, str) and value.startswith("https://") and len(value) <= 2048:
        return value
    return None


def new_verifier() -> str:
    """PKCE code_verifier: 43-128 characters of [A-Za-z0-9-._~] (RFC 7636 4.1)."""
    return secrets.token_urlsafe(48)


def challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


class GoogleOAuth:
    def __init__(
        self,
        http: httpx.AsyncClient,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._http = http
        self.client_id = client_id
        self._secret = client_secret
        self.redirect_uri = redirect_uri
        self._clock = clock
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched_at: float | None = None
        self._last_unknown: float | None = None

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self._secret)

    def authorize_url(self, state: str, verifier: str, nonce: str) -> str:
        query = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge(verifier),
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        return f"{AUTH_URL}?{urlencode(query)}"

    async def identity(self, code: str, verifier: str, nonce: str) -> GoogleIdentity:
        id_token = await self._exchange(code, verifier)
        claims = await self._verify(id_token)
        if claims.get("nonce") != nonce:
            raise LoginFailed("nonce mismatch")
        if claims.get("email_verified") is not True or not isinstance(claims.get("email"), str):
            raise LoginFailed("email not verified")
        return GoogleIdentity(sub=str(claims["sub"]), email=claims["email"].strip().lower(), picture=_picture(claims.get("picture")))

    async def _exchange(self, code: str, verifier: str) -> str:
        try:
            resp = await self._http.post(
                TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self._secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                    "code_verifier": verifier,
                },
                headers={"Accept": "application/json"},
                timeout=TIMEOUT,
            )
        except httpx.RequestError as e:
            raise LoginFailed(f"token endpoint unreachable ({type(e).__name__})") from None
        if resp.status_code != 200:
            raise LoginFailed(f"token endpoint said {resp.status_code}")
        try:
            token = resp.json()["id_token"]
        except (ValueError, KeyError, TypeError):
            raise LoginFailed("no id_token") from None
        if not isinstance(token, str):
            raise LoginFailed("no id_token")
        return token

    async def _verify(self, token: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise LoginFailed("bad id_token header") from None
        kid = header.get("kid")
        if header.get("alg") != "RS256" or not isinstance(kid, str):
            raise LoginFailed("unexpected id_token alg")
        key = await self._key(kid)
        try:
            return jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=ISSUERS,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
                leeway=CLOCK_LEEWAY,
            )
        except jwt.PyJWTError as e:
            raise LoginFailed(f"id_token rejected ({type(e).__name__})") from None

    async def _key(self, kid: str) -> jwt.PyJWK:
        now = self._clock()
        if self._fetched_at is None or now - self._fetched_at >= JWKS_TTL:
            await self._refresh()
        elif kid not in self._keys and (self._last_unknown is None or now - self._last_unknown >= UNKNOWN_KID_COOLDOWN):
            self._last_unknown = now  # Google rotated its keys: fetch once more
            await self._refresh()
        key = self._keys.get(kid)
        if key is None:
            raise LoginFailed("unknown id_token key")
        return key

    async def _refresh(self) -> None:
        try:
            resp = await self._http.get(JWKS_URL, timeout=TIMEOUT)
            items = resp.json()["keys"] if resp.status_code == 200 else None
        except (httpx.RequestError, ValueError, KeyError, TypeError):
            items = None
        if not isinstance(items, list):
            if self._keys:
                logger.warning("google_jwks_refresh_failed_using_previous_keys")
                return
            raise LoginFailed("google keys unavailable")
        keys: dict[str, jwt.PyJWK] = {}
        for item in items:
            try:
                keys[item["kid"]] = jwt.PyJWK(item)
            except (jwt.PyJWTError, KeyError, TypeError):
                logger.warning("google_jwks_key_skipped")
        if keys:
            self._keys = keys
            self._fetched_at = self._clock()
        elif not self._keys:
            raise LoginFailed("google keys unavailable")
