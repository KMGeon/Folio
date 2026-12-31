import httpx
import pytest
from pydantic import SecretStr, ValidationError

from folio_server.config import Settings
from folio_server.main import create_app

SECRETS = ("postgresql://u:pw-zzz@db/folio", "google-secret-zzz", "service-key-zzz")  # allow-secret


def test_repr_hides_secrets():
    s = Settings(
        server_database_url=SecretStr(SECRETS[0]),
        google_client_id="id",
        google_client_secret=SecretStr(SECRETS[1]),
        memory_service_key=SecretStr(SECRETS[2]),
    )
    text = repr(s) + str(s)
    for secret in SECRETS:
        assert secret not in text


def test_validation_error_hides_secrets(monkeypatch):
    monkeypatch.delenv("SERVER_DATABASE_URL", raising=False)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", SECRETS[1])
    monkeypatch.setenv("MEMORY_SERVICE_KEY", SECRETS[2])
    monkeypatch.setenv("SESSION_DAYS", "not-a-number")
    with pytest.raises(ValidationError) as e:
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]
    for secret in SECRETS:
        assert secret not in str(e.value)


def test_allowed_emails_are_trimmed_and_lowercased():
    s = Settings(server_database_url=SecretStr("postgresql://x"), folio_allowed_emails=" A@Example.com, ,b@example.com ")
    assert s.allowed_emails() == {"a@example.com", "b@example.com"}


def test_blue_green_settings_come_from_their_env_names(monkeypatch):
    monkeypatch.setenv("SERVER_DATABASE_URL", "postgresql://x")
    monkeypatch.setenv("FOLIO_SLOT", "green")
    monkeypatch.setenv("FOLIO_ROUTER_MAP", "/elsewhere/live.map")
    s = Settings()  # pyright: ignore[reportCallIssue]
    assert (s.folio_slot, s.folio_router_map) == ("green", "/elsewhere/live.map")


async def test_a_setting_of_a_removed_feature_does_not_stop_the_start(monkeypatch, database_url):
    """An installation's .env may still carry it, whatever its value."""
    monkeypatch.setenv("SERVER_DATABASE_URL", database_url)
    monkeypatch.setenv("MEM0_COMPAT_PROFILES", "not json")
    app = create_app(Settings(), run_scheduler=False)  # pyright: ignore[reportCallIssue]
    async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.get("/api/health")).status_code == 200
