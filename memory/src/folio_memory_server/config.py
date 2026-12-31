"""환경 변수 설정 (pydantic-settings). 이름은 `MEMORY_<필드>` (바깥 서비스 키만 원래 이름).

값이 없으면 기본값을 쓰고, 기본값이 없는 것(DB 주소·기본 계정)은 없으면 시작하지 않는다.
테스트·스크립트는 필드 이름으로 직접 만든다: `Settings(database_url=..., default_account=...)`.
"""

from __future__ import annotations

import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROFILE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
SCHEMA_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MEMORY_", hide_input_in_errors=True, frozen=True, validate_by_name=True, extra="ignore")

    # 비밀값은 SecretStr: 설정이나 실행 묶음(App)을 찍어도 값이 보이지 않는다. 쓰는 자리에서만 get_secret_value()로 꺼낸다
    database_url: SecretStr
    default_account: str  # 관리자 키·CLI가 쓰는 계정. 값은 환경 변수로
    admin_key: SecretStr | None = None  # memory를 따로 띄울 때와 시험에 쓰는 키. server는 service_key로 부른다
    service_key: SecretStr | None = None  # server → memory 서비스 키 (X-Folio-Service-Key)
    voyage_api_key: SecretStr | None = Field(None, validation_alias=AliasChoices("VOYAGE_API_KEY", "voyage_api_key"))
    anthropic_api_key: SecretStr | None = Field(None, validation_alias=AliasChoices("ANTHROPIC_API_KEY", "anthropic_api_key"))

    openai_api_key: SecretStr | None = Field(None, validation_alias=AliasChoices("OPENAI_API_KEY", "openai_api_key"))
    gemini_api_key: SecretStr | None = Field(None, validation_alias=AliasChoices("GEMINI_API_KEY", "gemini_api_key"))
    # 웹에서 넣은 AI 회사 키를 잠그는 열쇠 (32자 이상). 없으면 웹에서 키를 저장할 수 없다. 바꾸면 저장한 키를 다시 넣어야 한다.
    secret_key: SecretStr | None = None

    timezone: str = "Asia/Seoul"  # 스탠드업·활동 시간표의 하루 경계. server의 FOLIO_TIMEZONE과 같게
    language: str = "한국어"  # 노트·페이지·스탠드업을 쓰는 말 (예: English)

    db_schema: str | None = "memory"  # "public"이면 스키마를 따로 만들지 않고 public에 둔다

    embed_model: str = "voyage-4-lite"
    rerank_model: str = "rerank-3-lite"
    extract_model: str = "claude-haiku-5-5"
    dream_model: str = "claude-sonnet-5-5"
    fake_models: bool = False
    rerank_candidates: int = 30
    rerank_timeout: float = 1.2
    keyword_weight: float = 0.5
    # 재정렬 모델이 답하지 못한 검색에서, 뜻이 이만큼 가까운(1 - 코사인 거리) 기억은 낱말이 안 맞아도 주입 기준(min_score)을 통과시킨다.
    # 알맞은 값이 검색용 모델마다 달라 기본은 꺼 둔다: 그때는 질문의 낱말이 맞은 기억만 통과한다 (search/gate.py)
    min_similarity: float | None = Field(None, ge=0, le=1)
    # repo 이름이 이 glob 중 하나와 맞으면 profile "work" (JSON 목록, 예: ["acme-*"]). 비면 전부 personal.
    work_repo_patterns: tuple[str, ...] = ()

    # 노트를 뽑는 때: 아직 안 뽑은 사용자 말이 이만큼 쌓였거나(0이면 대화 중에는 뽑지 않는다), 대화가 이만큼 조용해졌을 때
    extract_every_turns: int = Field(5, ge=0)
    extract_quiet_seconds: int = 300
    # 추출 한 번에 모델에 주는 세션 기록의 글자 수. 넘는 세션은 앞에서부터 이만큼씩 나눠 뽑는다 (줄 하나가 더 길면 그 줄만 따로)
    extract_input_chars: int = Field(60000, ge=2000)
    dream_delay_seconds: int = 300  # "기억해"로 남긴 기억 → 드림
    # 대화에서 뽑은 노트 → 드림. 노트는 대화 중에도 자주 나오므로 모아서 한 번에 정리한다 (dream_delay_seconds보다 짧게는 못 한다)
    dream_notes_delay_seconds: int = 1800
    # 페이지 돌아보기를 하루에 몇 번까지 하나 (칸마다. 한 번에 AI를 한 번 부르고 가까운 페이지 다섯 장쯤을 본다). 0이면 하지 않는다
    review_daily_runs: int = Field(20, ge=0)
    dream_auto_apply: bool = True  # 드림이 낸 카드를 바로 반영하고 나 프로필도 고친다 (끄면 카드는 웹에서 손으로 승인, 프로필은 그대로)
    job_lease_seconds: int = Field(900, gt=0)  # 작업자가 죽으면 이만큼 뒤 다른 작업자가 다시 가져간다
    worker_idle_seconds: float = Field(2.0, gt=0)  # 할 일이 없을 때 쉬는 시간
    worker_schedule_seconds: float = Field(60.0, gt=0)  # 추출·드림 예약 주기
    worker_stop_timeout_seconds: float = Field(240.0, gt=0)  # SIGTERM 뒤 지금 작업을 기다리는 한도. 넘으면 작업을 되돌리고 끝낸다

    @property
    def notes_to_dream_seconds(self) -> int:
        return max(self.dream_delay_seconds, self.dream_notes_delay_seconds)

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, v: str):
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"MEMORY_TIMEZONE: 모르는 시간대입니다: {v}") from None
        return v

    @field_validator("language")
    @classmethod
    def _one_short_line(cls, v: str):
        if not re.fullmatch(r"[^\W\d_][\w ()\-]{0,39}", v):
            raise ValueError("MEMORY_LANGUAGE: 말 이름만 적습니다 (예: English)")
        return v

    @field_validator("secret_key")
    @classmethod
    def _secret_is_long(cls, v: SecretStr | None):
        if v is not None and len(v) < 32:
            raise ValueError("MEMORY_SECRET_KEY: 32자 이상이어야 합니다")
        return v

    @field_validator(
        "admin_key",
        "service_key",
        "voyage_api_key",
        "anthropic_api_key",
        "openai_api_key",
        "gemini_api_key",
        "secret_key",
        "min_similarity",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, v: object):
        return None if v == "" else v  # compose의 `${X:-}`는 빈 문자열로 온다 = 설정 안 함. 0은 값이다

    @field_validator("db_schema", mode="before")
    @classmethod
    def _schema(cls, v: str | None):
        return schema_name(v)


def schema_name(value: str | None) -> str | None:
    """DB 스키마 이름 확인. "public"(또는 None)이면 None = 스키마를 따로 만들지 않는다."""
    if value is None or value == "public":
        return None
    if not SCHEMA_RE.match(value):
        raise ValueError(f"invalid MEMORY_DB_SCHEMA: {value!r}")
    return value


def load() -> Settings:
    return Settings()  # type: ignore[call-arg]  # 필수 값은 환경 변수에서


__all__ = ["PROFILE_RE", "Settings", "load", "schema_name"]
