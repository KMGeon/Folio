from importlib.metadata import version

import pytest


async def test_health_returns_ok_without_auth(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": version("folio-server")}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
async def test_fastapi_own_docs_disabled(client, path):
    assert (await client.get(path)).status_code == 404


async def test_openapi_is_served_under_api_for_the_web_types(client):
    r = await client.get("/api/openapi.json")
    assert r.status_code == 200
    paths = r.json()["paths"]
    assert "/api/me" in paths and "/api/auth/google/start" in paths
    assert not [p for p in paths if p.startswith(("/api/dream", "/api/sessions", "/api/summary", "/api/v1", "/api/mem0"))]
