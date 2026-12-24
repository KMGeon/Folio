import pytest
from pydantic import SecretStr, ValidationError

from folio_server.config import Settings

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


def test_no_supabase_or_mem0_proxy_settings_left():
    names = set(Settings.model_fields)
    assert not [name for name in names if "supabase" in name]
    assert not names & {"mem0_url", "mem0_admin_api_key", "mem0_timeout", "legacy_tokens", "legacy_handle", "usage_dir"}


def test_allowed_emails_are_trimmed_and_lowercased():
    s = Settings(server_database_url=SecretStr("postgresql://x"), folio_allowed_emails=" A@Example.com, ,b@example.com ")
    assert s.allowed_emails() == {"a@example.com", "b@example.com"}


def test_blue_green_settings_come_from_their_env_names(monkeypatch):
    monkeypatch.setenv("SERVER_DATABASE_URL", "postgresql://x")
    monkeypatch.setenv("FOLIO_SLOT", "green")
    monkeypatch.setenv("FOLIO_ROUTER_MAP", "/elsewhere/live.map")
    s = Settings()  # pyright: ignore[reportCallIssue]
    assert (s.folio_slot, s.folio_router_map) == ("green", "/elsewhere/live.map")
