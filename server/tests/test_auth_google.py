"""Google sign-in (code + PKCE), the session cookie, logout and /api/me — CONTRACTS 5장."""

import base64
import hashlib
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from tests.conftest import PUBLIC

from folio_server.auth import google
from folio_server.auth.router import STATE_COOKIE, safe_next
from folio_server.auth.session import COOKIE, session_hash

CLIENT_ID = "client-id.test"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwks(key=KEY, kid="k1") -> dict:
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    return {"keys": [{**jwk, "kid": kid, "alg": "RS256", "use": "sig"}]}


def id_token(nonce, sub="google-sub-1", email="owner@example.com", verified=True, key=KEY, kid="k1", **over) -> str:
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": sub,
        "email": email,
        "email_verified": verified,
        "iat": now,
        "exp": now + 600,
        "nonce": nonce,
        **over,
    }
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


async def start(client, next_path="/inbox"):
    r = await client.get("/api/auth/google/start", params={"next": next_path})
    assert r.status_code == 302
    q = parse_qs(urlsplit(r.headers["location"]).query)
    return r, {k: v[0] for k, v in q.items()}


class Google:
    """Google's token and key endpoints. Remembers what the server sent to the token endpoint."""

    def __init__(self, mock: respx.MockRouter):
        self.sent: dict = {}
        self.token = None
        mock.get(google.JWKS_URL).mock(return_value=httpx.Response(200, json=jwks()))
        mock.post(google.TOKEN_URL).mock(side_effect=self._token)

    def _token(self, request: httpx.Request) -> httpx.Response:
        self.sent = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        if self.token is None:
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"id_token": self.token, "access_token": "at", "token_type": "Bearer"})


@pytest.fixture
def g():
    with respx.mock(assert_all_called=False) as mock:
        yield Google(mock)


async def sign_in(client, g, next_path="/inbox", **claims):
    r, q = await start(client, next_path)
    g.token = id_token(q["nonce"], **claims)
    return await client.get("/api/auth/google/callback", params={"state": q["state"], "code": "the-code"})


async def test_start_redirects_to_google_with_pkce_and_binds_state(client, sql):
    r, q = await start(client)
    assert r.headers["location"].startswith(google.AUTH_URL + "?")
    assert q["client_id"] == CLIENT_ID
    assert q["redirect_uri"] == PUBLIC + "/api/auth/google/callback"
    assert q["response_type"] == "code" and q["scope"] == "openid email profile"
    assert q["code_challenge_method"] == "S256" and len(q["code_challenge"]) == 43
    assert client.cookies.get(STATE_COOKIE) == q["state"]
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie and "samesite=lax" in cookie.lower()
    # Only the hash of the state is stored, with its verifier.
    (state_hash, verifier, next_path) = sql.execute("select state_hash, verifier, next_path from app.login_states").fetchone()
    assert state_hash == hashlib.sha256(q["state"].encode()).hexdigest()
    assert q["code_challenge"] == base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert next_path == "/inbox"


async def test_callback_makes_account_session_and_redirects(client, g, sql):
    r = await sign_in(client, g)
    assert r.status_code == 302
    assert r.headers["location"] == PUBLIC + "/inbox"
    # The code went to Google with the PKCE verifier and our redirect address.
    assert g.sent["code"] == "the-code" and g.sent["grant_type"] == "authorization_code"
    assert g.sent["redirect_uri"] == PUBLIC + "/api/auth/google/callback"
    assert len(g.sent["code_verifier"]) >= 43
    raw = client.cookies.get(COOKIE)
    assert raw and len(base64.urlsafe_b64decode(raw + "==")) == 32
    set_cookie = [v for k, v in r.headers.multi_items() if k == "set-cookie" and v.startswith(COOKIE + "=")][0]
    assert "HttpOnly" in set_cookie and "Secure" in set_cookie and "Path=/" in set_cookie and "Max-Age=2592000" in set_cookie
    assert sql.execute("select token_hash from app.login_sessions").fetchone()[0] == session_hash(raw)
    assert sql.execute("select count(*) from app.login_states").fetchone()[0] == 0  # used up
    acc = sql.execute("select handle, role, google_sub, email, memory_account from app.accounts").fetchone()
    assert acc == ("owner", "master", "google-sub-1", "owner@example.com", "owner")  # the first one owns the server
    me = await client.get("/api/me")
    assert me.status_code == 200
    assert me.json() == {
        "account_id": me.json()["account_id"],
        "handle": "owner",
        "role": "master",
        "email": "owner@example.com",
        "picture_url": None,
        "site": {"owner_name": "사용자님", "human_desk": None, "timezone": "Asia/Seoul"},
    }
    assert me.headers["cache-control"] == "no-store"


async def test_known_google_sub_signs_into_its_account(client, g, make, sql):
    acc = make.account("mugeon", "master", email="old@example.com", google_sub="google-sub-1")
    r = await sign_in(client, g, email="new@example.com")  # not even on the allowed list
    assert r.status_code == 302 and r.headers["location"] == PUBLIC + "/inbox"
    assert (await client.get("/api/me")).json()["account_id"] == acc
    assert sql.execute("select count(*) from app.accounts").fetchone()[0] == 1


async def test_imported_account_is_linked_by_email(client, g, make, sql):
    acc = make.account("mugeon", "master", email="Owner@Example.com")
    await sign_in(client, g, sub="new-sub")
    assert (await client.get("/api/me")).json()["account_id"] == acc
    assert sql.execute("select google_sub from app.accounts").fetchone()[0] == "new-sub"


async def test_google_photo_is_kept_and_refreshed_on_every_sign_in(client, g, make, sql):
    make.account("mugeon", "master", email="owner@example.com", google_sub="google-sub-1")
    await sign_in(client, g, picture="https://lh3.googleusercontent.com/a/one")
    assert (await client.get("/api/me")).json()["picture_url"] == "https://lh3.googleusercontent.com/a/one"
    await sign_in(client, g, picture="https://lh3.googleusercontent.com/a/two")
    assert sql.execute("select picture_url from app.accounts").fetchone()[0] == "https://lh3.googleusercontent.com/a/two"
    # A photo removed at Google is removed here too.
    await sign_in(client, g)
    assert (await client.get("/api/me")).json()["picture_url"] is None


@pytest.mark.parametrize("picture", ["http://example.com/a.png", "javascript:alert(1)", 42, "https://example.com/" + "a" * 2100])
async def test_a_photo_that_is_not_a_plain_https_address_is_dropped(client, g, sql, picture):
    await sign_in(client, g, picture=picture)
    assert sql.execute("select picture_url from app.accounts").fetchone()[0] is None


async def test_email_not_allowed_gets_no_account(client, g, sql):
    r = await sign_in(client, g, email="stranger@example.com")
    assert r.status_code == 302 and r.headers["location"] == PUBLIC + "/login?error=not_allowed"
    assert sql.execute("select count(*) from app.accounts").fetchone()[0] == 0
    assert COOKIE not in client.cookies


async def test_handle_taken_gets_a_number(client, g, make):
    make.account("owner", "member", email="someone-else@example.com", google_sub="other")
    await sign_in(client, g)
    assert (await client.get("/api/me")).json()["handle"] == "owner2"


@pytest.mark.parametrize(
    "claims,reason",
    [
        ({"verified": False}, "email not verified"),
        ({"aud": "someone-else"}, "aud"),
        ({"iss": "https://evil.example.com"}, "iss"),
        ({"exp": int(time.time()) - 3600}, "expired"),
        ({"key": OTHER_KEY}, "signature"),
        ({"kid": "unknown"}, "kid"),
    ],
)
async def test_bad_id_token_is_refused(client, g, sql, claims, reason):
    r, q = await start(client)
    g.token = id_token(q["nonce"], **claims)
    r = await client.get("/api/auth/google/callback", params={"state": q["state"], "code": "c"})
    assert r.headers["location"] == PUBLIC + "/login?error=google", reason
    assert sql.execute("select count(*) from app.login_sessions").fetchone()[0] == 0


async def test_wrong_nonce_is_refused(client, g):
    r, q = await start(client)
    g.token = id_token("another-nonce")
    r = await client.get("/api/auth/google/callback", params={"state": q["state"], "code": "c"})
    assert r.headers["location"].endswith("error=google")


async def test_state_must_match_this_browser_and_is_single_use(client, g, sql):
    r, q = await start(client)
    g.token = id_token(q["nonce"])
    # Another state than the one in this browser's cookie.
    bad = await client.get("/api/auth/google/callback", params={"state": "forged", "code": "c"})
    assert bad.headers["location"].endswith("error=state")
    assert STATE_COOKIE not in client.cookies  # a failed callback ends this browser's attempt
    client.cookies.set(STATE_COOKIE, q["state"])
    ok = await client.get("/api/auth/google/callback", params={"state": q["state"], "code": "c"})
    assert ok.headers["location"] == PUBLIC + "/inbox"
    client.cookies.set(STATE_COOKIE, q["state"])
    replay = await client.get("/api/auth/google/callback", params={"state": q["state"], "code": "c"})
    assert replay.headers["location"].endswith("error=expired")
    assert sql.execute("select count(*) from app.login_sessions").fetchone()[0] == 1


async def test_google_error_and_token_endpoint_failure(client, g):
    r = await client.get("/api/auth/google/callback", params={"error": "access_denied"})
    assert r.headers["location"].endswith("error=cancelled")
    r, q = await start(client)
    g.token = None  # Google refuses the code
    r = await client.get("/api/auth/google/callback", params={"state": q["state"], "code": "c"})
    assert r.headers["location"].endswith("error=google")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("/inbox?x=1", "/inbox?x=1"),
        ("//evil.example.com", "/"),
        ("/\\evil.example.com", "/"),
        ("https://evil.example.com", "/"),
        ("", "/"),
        (None, "/"),
        ("/a\nb", "/"),
    ],
)
def test_next_is_only_a_local_path(raw, expected):
    assert safe_next(raw) == expected


async def test_unconfigured_google_is_503(app, client):
    app.state.google._secret = ""
    assert (await client.get("/api/auth/google/start")).status_code == 503


async def test_logout_deletes_session_and_cookie(client, make, sql):
    h = await make.login(make.account("owner"))
    assert (await client.get("/api/me", headers=h)).status_code == 200
    r = await client.post("/api/auth/logout", headers=h)
    assert r.status_code == 204
    assert f'{COOKIE}=""' in r.headers["set-cookie"] and "Max-Age=0" in r.headers["set-cookie"]
    assert sql.execute("select count(*) from app.login_sessions").fetchone()[0] == 0
    assert (await client.get("/api/me", headers=h)).status_code == 401
    # Again, without a session: still fine.
    assert (await client.post("/api/auth/logout")).status_code == 204


async def test_logout_from_another_site_is_refused(client, make, sql):
    h = await make.login(make.account("owner"))
    r = await client.post("/api/auth/logout", headers={**h, "Origin": "https://evil.example.com"})
    assert r.status_code == 403
    assert sql.execute("select count(*) from app.login_sessions").fetchone()[0] == 1


async def test_expired_session_is_refused(client, make, sql):
    h = await make.login(make.account("owner"))
    sql.execute("update app.login_sessions set expires_at = now() - interval '1 second'")
    assert (await client.get("/api/me", headers=h)).status_code == 401


async def test_bearer_header_is_not_a_session(client, make):
    token = make.token(make.account("owner"))
    assert (await client.get("/api/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401
