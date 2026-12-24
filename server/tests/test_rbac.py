import pytest
from tests.conftest import bearer

from folio_server.auth.rbac import permits


def test_permissions_fail_closed_and_master_inherits_admin():
    assert permits("master", "accounts:manage")
    assert permits("master", "system:manage")
    assert permits("admin", "memory:all")
    assert not permits("admin", "accounts:manage")
    assert not permits("member", "memory:all")
    assert not permits("unexpected", "accounts:manage")


@pytest.mark.parametrize("role", ["admin", "member"])
async def test_only_master_can_manage_accounts(client, make, role):
    me = make.account("someone", role)
    target = make.account("target", "member")
    h = await make.login(me)
    assert (await client.get("/api/accounts", headers=h)).status_code == 403
    assert (await client.patch(f"/api/accounts/{target}/role", json={"role": "admin"}, headers=h)).status_code == 403


async def test_master_role_changes_are_constrained(client, make, sql):
    master = make.account("owner", "master")
    target = make.account("member", "member")
    h = await make.login(master)
    listed = (await client.get("/api/accounts", headers=h)).json()
    rest = {"disabled": False, "has_password": False}
    assert listed == [
        {"id": master, "handle": "owner", "role": "master", **rest},
        {"id": target, "handle": "member", "role": "member", **rest},
    ]
    result = await client.patch(f"/api/accounts/{target}/role", json={"role": "admin"}, headers=h)
    assert result.status_code == 200 and result.json()["role"] == "admin"
    assert sql.execute("select role from app.accounts where id = %s", (target,)).fetchone()[0] == "admin"
    for body in [{"role": "master"}, {"role": "admin", "p_actor": target}]:
        assert (await client.patch(f"/api/accounts/{target}/role", json=body, headers=h)).status_code == 422
    # The master cannot demote themself, and an unknown account is a conflict too.
    assert (await client.patch(f"/api/accounts/{master}/role", json={"role": "member"}, headers=h)).status_code == 409
    missing = "00000000-0000-4000-8000-000000000009"
    assert (await client.patch(f"/api/accounts/{missing}/role", json={"role": "member"}, headers=h)).status_code == 409


async def test_only_one_master_can_exist(make):
    import psycopg

    make.account("owner", "master")
    with pytest.raises(psycopg.errors.UniqueViolation):
        make.account("second", "master")


async def test_account_management_requires_session_not_api_key(client, make):
    token = make.token(make.account("owner", "master"))
    assert (await client.get("/api/accounts", headers={"X-API-Key": token})).status_code == 401
    assert (await client.get("/api/accounts", headers=bearer(token))).status_code == 401


async def test_role_change_from_another_site_is_refused(client, make):
    master = make.account("owner", "master")
    target = make.account("member", "member")
    h = {**(await make.login(master)), "Origin": "https://evil.example.com"}
    assert (await client.patch(f"/api/accounts/{target}/role", json={"role": "admin"}, headers=h)).status_code == 403
