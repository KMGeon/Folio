"""Sign-in with a name and a password, on a server without Google keys."""

import asyncio
import io
import string

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from tests.conftest import PUBLIC, Make, bearer

from folio_server import cli
from folio_server.accounts import service as accounts
from folio_server.auth import throttle
from folio_server.auth.session import COOKIE
from folio_server.config import Settings
from folio_server.main import create_app

CODE = "setup-" + string.ascii_lowercase[:14]
PW = "correct horse " + "battery"
NEW = "another long " + "phrase"


def without_google(settings, **over) -> Settings:
    return settings.model_copy(
        update={"google_client_id": "", "google_client_secret": SecretStr(""), "folio_setup_code": SecretStr(CODE), **over}
    )


def browser(app, base=PUBLIC, ip="192.0.2.1") -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(ip, 1)), base_url=base, headers={"Origin": base})


@pytest.fixture
async def papp(settings, sql):
    a = create_app(without_google(settings), run_scheduler=False)
    async with a.router.lifespan_context(a):
        yield a


@pytest.fixture
async def web(papp):
    async with browser(papp) as c:
        yield c


async def setup(web, handle="alice", password=PW, code=CODE):
    return await web.post("/api/auth/setup", json={"code": code, "handle": handle, "password": password})


async def login(web, handle="alice", password=PW):
    return await web.post("/api/auth/password/login", json={"handle": handle, "password": password})


async def test_first_visit_makes_the_master_once(papp, web, sql):
    assert (await web.get("/api/auth/methods")).json() == {"google": False, "password": True, "setup_required": True}
    assert (await setup(web, code="wrong")).status_code == 403
    assert (await setup(web, handle="Alice")).status_code == 204
    me = (await web.get("/api/me")).json()
    assert (me["handle"], me["role"], me["email"]) == ("alice", "master", None)
    assert (await web.get("/api/auth/methods")).json()["setup_required"] is False
    async with browser(papp) as other:
        assert (await setup(other, handle="mallory")).status_code == 409
        assert (await other.get("/api/me")).status_code == 401
    stored = sql.execute("select password_hash from app.accounts").fetchall()
    assert len(stored) == 1 and stored[0][0].startswith("$argon2id$") and PW not in stored[0][0]


async def test_two_setups_at_once_make_one_master(papp, sql):
    async with browser(papp) as a, browser(papp) as b:
        codes = sorted(r.status_code for r in await asyncio.gather(setup(a, "alice"), setup(b, "mallory")))
    assert codes == [204, 409]
    assert sql.execute("select count(*) from app.accounts").fetchone()[0] == 1


async def test_setup_needs_a_code_on_the_server(settings, sql):
    a = create_app(without_google(settings, folio_setup_code=SecretStr("")), run_scheduler=False)
    async with a.router.lifespan_context(a), browser(a) as c:
        assert (await setup(c, code="")).status_code == 503


async def test_sign_in_and_out(papp, web):
    await setup(web)
    async with browser(papp) as c:
        for handle, password in [("alice", "wrong password"), ("nobody", PW)]:
            r = await login(c, handle, password)
            assert (r.status_code, r.json()["detail"]) == (401, "아이디나 비밀번호가 맞지 않습니다")
        r = await login(c, " ALICE ")
        assert r.status_code == 204 and "Secure" in r.headers["set-cookie"] and "HttpOnly" in r.headers["set-cookie"]
        assert (await c.get("/api/me")).status_code == 200
        assert (await c.post("/api/auth/logout")).status_code == 204
        assert (await c.get("/api/me")).status_code == 401


async def test_cookie_is_kept_on_plain_http(settings, sql):
    """A home server on http://192.168.x.x: a Secure cookie would be thrown away and sign-in would loop."""
    lan = "http://192.168.0.10:8080"
    a = create_app(without_google(settings, folio_public_url=lan), run_scheduler=False)
    async with a.router.lifespan_context(a), browser(a, lan) as c:
        r = await setup(c)
        assert r.status_code == 204 and "Secure" not in r.headers["set-cookie"]
        assert (await c.get("/api/me")).status_code == 200


@pytest.mark.parametrize("path", ["/api/auth/setup", "/api/auth/password/login"])
async def test_another_site_cannot_sign_a_browser_in(web, path):
    body = {"handle": "alice", "password": PW, **({"code": CODE} if path.endswith("setup") else {})}
    assert (await web.post(path, json=body, headers={"Origin": "https://evil.example.com"})).status_code == 403


async def test_an_address_waits_after_ten_guesses_but_others_do_not(papp, web, sql):
    await setup(web)
    async with browser(papp, ip="198.51.100.1") as bad:
        codes = [(await login(bad, password="wrong password")).status_code for _ in range(12)]
        assert codes == [401] * 10 + [429] * 2
        r = await login(bad)  # the right password waits too
        assert r.status_code == 429 and 1 <= int(r.headers["retry-after"]) <= 30
        async with browser(papp, ip="203.0.113.9") as owner:
            assert (await login(owner)).status_code == 204  # a stranger cannot keep the owner out
        sql.execute("update app.login_attempts set blocked_until = now() - interval '1 second' where blocked_until is not null")
        assert (await login(bad)).status_code == 204
        assert (await login(bad, password="wrong password")).status_code == 401  # counted from zero again
    keys = [k for (k,) in sql.execute("select key from app.login_attempts").fetchall()]
    assert all(len(k) == 64 and "alice" not in k for k in keys)


async def test_guessing_from_many_addresses_is_slowed_too(papp, web, sql, monkeypatch):
    await setup(web)
    monkeypatch.setattr(throttle, "FREE_PER_USER", 5)
    codes = []
    for i in range(6):
        async with browser(papp, ip=f"198.51.100.{i}") as c:
            codes.append((await login(c, password="wrong password")).status_code)
    assert codes == [401] * 5 + [429]


async def test_a_blocked_address_stops_counting_against_accounts(papp, web, sql):
    await setup(web)
    async with browser(papp, ip="198.51.100.1") as bad:
        for _ in range(30):
            await login(bad, password="wrong password")
    n = sql.execute("select failures from app.login_attempts where key = %s", (throttle.per_user("alice").key,)).fetchone()[0]
    assert n == 10


async def test_a_reset_during_the_password_check_wins(papp, web, monkeypatch):
    await setup(web)
    made = await web.post("/api/accounts", json={"handle": "bob", "password": PW})
    real = papp.state.passwords.verify

    async def slow(stored, password):
        ok = await real(stored, password)
        await web.put(f"/api/accounts/{made.json()['id']}/password", json={"password": NEW})
        return ok

    monkeypatch.setattr(papp.state.passwords, "verify", slow)
    async with browser(papp) as c:
        assert (await login(c, "bob")).status_code == 401
        assert (await c.get("/api/me")).status_code == 401


async def test_a_password_account_moves_to_google(papp, web, sql, settings, monkeypatch):
    await setup(web)
    monkeypatch.setenv("SERVER_DATABASE_URL", settings.server_database_url.get_secret_value())
    run = lambda *a: asyncio.to_thread(cli.main, ["set-email", *a])  # noqa: E731
    assert await run("alice", "not-an-email") == 1 and await run("nobody", "owner@example.com") == 1
    assert await run("alice", "owner@example.com") == 0
    row = await accounts.for_google(papp.state.db, sub="g-1", email="owner@example.com", allowed=frozenset({"owner@example.com"}))
    assert (row.handle, row.role, row.memory_account) == ("alice", "master", "alice")
    assert await run("alice", "friend@example.com") == 1  # already linked


async def test_guesses_at_the_same_moment_are_all_counted(papp, web):
    await setup(web)
    codes = [r.status_code for r in await asyncio.gather(*(login(web, password="wrong password") for _ in range(16)))]
    assert codes.count(401) == 10 and codes.count(429) == 6


async def test_change_password_signs_other_browsers_out(papp, web):
    await setup(web)
    async with browser(papp) as other:
        await login(other)
        r = await web.post("/api/auth/password", json={"current": "wrong password", "new": NEW})
        assert r.status_code == 400
        assert (await web.post("/api/auth/password", json={"current": PW, "new": NEW})).status_code == 204
        assert (await web.get("/api/me")).status_code == 200
        assert (await other.get("/api/me")).status_code == 401
        assert (await login(other)).status_code == 401
        assert (await login(other, password=NEW)).status_code == 204


@pytest.mark.parametrize("body", [{"password": "tiny-pw"}, {"password": "x" * 257}, {"handle": "a b"}, {"handle": "x"}])
async def test_a_refused_body_is_not_repeated(web, body):
    sent = {"code": CODE, "handle": "alice", "password": PW, **body}
    r = await web.post("/api/auth/setup", json=sent)
    assert r.status_code == 422 and sent["password"] not in r.text and CODE not in r.text


async def test_master_runs_the_accounts(papp, web, sql):
    await setup(web)
    made = await web.post("/api/accounts", json={"handle": "bob", "password": PW})
    assert made.status_code == 201 and made.json()["role"] == "member" and made.json()["has_password"] is True
    assert (await web.post("/api/accounts", json={"handle": "bob", "password": PW})).status_code == 409
    bob = made.json()["id"]
    token = Make(sql, papp).token(bob, agent="codex")
    async with browser(papp) as c:
        assert (await login(c, "bob")).status_code == 204
        assert (await c.post("/api/accounts", json={"handle": "eve", "password": PW})).status_code == 403
        assert (await c.get("/mcp/inbox", headers=bearer(token))).status_code == 200

        assert (await web.put(f"/api/accounts/{bob}/password", json={"password": NEW})).status_code == 200
        assert (await c.get("/api/me")).status_code == 401
        assert (await login(c, "bob", NEW)).status_code == 204

        # Stopped: browser, sign-in and tokens all end at once; back in use, they work again.
        assert (await web.patch(f"/api/accounts/{bob}/disabled", json={"disabled": True})).json()["disabled"] is True
        assert (await c.get("/api/me")).status_code == 401
        assert (await login(c, "bob", NEW)).status_code == 401
        assert (await c.get("/mcp/inbox", headers=bearer(token))).status_code == 401
        assert (await web.patch(f"/api/accounts/{bob}/disabled", json={"disabled": False})).status_code == 200
        assert (await c.get("/mcp/inbox", headers=bearer(token))).status_code == 200
    me = (await web.get("/api/me")).json()["account_id"]
    assert (await web.patch(f"/api/accounts/{me}/disabled", json={"disabled": True})).status_code == 409
    assert (await web.put(f"/api/accounts/{me}/password", json={"password": NEW})).status_code == 409


async def test_a_new_name_never_opens_another_accounts_memory(web, sql):
    await setup(web)
    sql.execute("insert into app.accounts (handle, memory_account) values ('old', 'kim')")
    assert (await web.post("/api/accounts", json={"handle": "kim", "password": PW})).status_code == 409


async def test_password_sign_in_is_off_with_google(client, make):
    owner = make.account("owner", "master")
    h = await make.login(owner)
    assert (await client.get("/api/auth/methods")).json() == {"google": True, "password": False, "setup_required": False}
    assert (await setup(client)).status_code == 404
    assert (await login(client)).status_code == 404
    assert (await client.post("/api/accounts", json={"handle": "bob", "password": PW}, headers=h)).status_code == 404


async def test_operator_resets_a_forgotten_password(papp, web, sql, settings, monkeypatch, capsys):
    await setup(web)
    for _ in range(11):
        await login(web, password="wrong password")
    monkeypatch.setenv("SERVER_DATABASE_URL", settings.server_database_url.get_secret_value())

    def reset(handle, line):
        monkeypatch.setattr("sys.stdin", io.StringIO(line + "\n"))
        return cli.main(["reset-password", handle])

    assert await asyncio.to_thread(reset, "alice", "short") == 1
    assert await asyncio.to_thread(reset, "nobody", NEW) == 1
    assert await asyncio.to_thread(reset, "Alice", NEW) == 0
    out = capsys.readouterr()
    assert NEW not in out.out + out.err
    assert (await web.get("/api/me")).status_code == 401
    async with browser(papp, ip="203.0.113.7") as c:
        assert (await login(c, password=NEW)).status_code == 204
        assert c.cookies.get(COOKIE)


def test_settings_refuse_a_weak_code_and_half_a_google_setup():
    url = {"server_database_url": "postgresql://x"}
    with pytest.raises(ValidationError):
        Settings(**url, folio_setup_code="short")  # pyright: ignore[reportArgumentType]
    with pytest.raises(ValidationError):
        Settings(**url, google_client_id="only-id")  # pyright: ignore[reportArgumentType]
