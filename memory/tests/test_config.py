"""환경 변수 → 설정 (pydantic-settings)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from folio_memory_server import config

BASE = {"MEMORY_DATABASE_URL": "postgresql://u@db/folio", "MEMORY_DEFAULT_ACCOUNT": "owner"}


@pytest.fixture
def env(monkeypatch):
    for k in list(__import__("os").environ):
        if k.startswith("MEMORY_") or k in ("VOYAGE_API_KEY", "ANTHROPIC_API_KEY"):
            monkeypatch.delenv(k)

    def _set(**kv):
        for k, v in {**BASE, **kv}.items():
            monkeypatch.setenv(k, v)

    return _set


def test_env_names_and_types(env):
    env(
        MEMORY_WORK_REPO_PATTERNS='["acme-*", "globex*"]',
        MEMORY_FAKE_MODELS="1",
        MEMORY_JOB_LEASE_SECONDS="120",
        VOYAGE_API_KEY="v-test",  # allow-secret
        MEMORY_SERVICE_KEY="svc-test",  # allow-secret
    )
    s = config.load()
    assert s.database_url.get_secret_value() == BASE["MEMORY_DATABASE_URL"] and s.default_account == "owner"
    assert s.work_repo_patterns == ("acme-*", "globex*")
    assert s.fake_models is True and s.job_lease_seconds == 120
    assert s.voyage_api_key.get_secret_value() == "v-test" and s.service_key.get_secret_value() == "svc-test"
    assert s.db_schema == "memory"  # 기본은 CONTRACTS §1의 스키마


def test_printed_settings_hide_every_secret(env):
    names = ("MEMORY_ADMIN_KEY", "MEMORY_SERVICE_KEY", "MEMORY_SECRET_KEY")
    names += ("VOYAGE_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY")
    env(MEMORY_DATABASE_URL="postgresql://u:hidden-pw@db/folio", **{n: f"hidden-{n}-{'x' * 32}" for n in names})  # allow-secret
    s = config.load()
    assert s.gemini_api_key and "hidden" not in f"{s!r} {s} {s.model_dump()} {s.model_dump_json()}"


def test_defaults_carry_no_deployment_values(env):
    env()
    s = config.load()
    assert s.work_repo_patterns == () and s.admin_key is None and s.service_key is None


def test_blank_keys_mean_unset(env):
    env(MEMORY_ADMIN_KEY="", MEMORY_SERVICE_KEY="", ANTHROPIC_API_KEY="")
    s = config.load()
    assert s.admin_key is None and s.service_key is None and s.anthropic_api_key is None


def test_required_values_fail_loudly(env, monkeypatch):
    env()
    monkeypatch.delenv("MEMORY_DEFAULT_ACCOUNT")
    with pytest.raises(ValidationError):
        config.load()


def test_schema_setting(env):
    env(MEMORY_DB_SCHEMA="public")
    assert config.load().db_schema is None
    env(MEMORY_DB_SCHEMA="Bad-Schema")
    with pytest.raises(ValidationError):
        config.load()
    env(MEMORY_DB_SCHEMA="")
    with pytest.raises(ValidationError):
        config.load()


def test_lease_must_be_positive(env):
    env(MEMORY_JOB_LEASE_SECONDS="0")
    with pytest.raises(ValidationError, match="job_lease_seconds"):
        config.load()


def test_extract_input_budget_has_a_floor(env):
    env(MEMORY_EXTRACT_INPUT_CHARS="20000")
    assert config.load().extract_input_chars == 20000
    env(MEMORY_EXTRACT_INPUT_CHARS="1999")  # 너무 작으면 줄마다 따로 불러 호출 수만 는다
    with pytest.raises(ValidationError, match="extract_input_chars"):
        config.load()


def test_min_similarity_is_off_unless_set(env):
    env()
    assert config.load().min_similarity is None
    env(MEMORY_MIN_SIMILARITY="")  # compose는 적지 않은 값을 빈 문자열로 넘긴다
    assert config.load().min_similarity is None
    env(MEMORY_MIN_SIMILARITY="0.35")
    assert config.load().min_similarity == 0.35
    env(MEMORY_MIN_SIMILARITY="1.5")  # 1 - 코사인 거리는 1을 넘지 않는다
    with pytest.raises(ValidationError, match="min_similarity"):
        config.load()
    # 0은 "설정 안 함"이 아니라 값이다 (뜻 검색 후보이기만 하면 통과)
    assert config.Settings(database_url=BASE["MEMORY_DATABASE_URL"], default_account="owner", min_similarity=0).min_similarity == 0.0
