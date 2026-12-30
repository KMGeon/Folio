import re
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROFILE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")  # memory's profile_name rule

DEFAULT_TIMEZONE = "Asia/Seoul"


class Settings(BaseSettings):
    # Secrets are SecretStr and input is hidden in validation errors, so neither
    # repr(settings) nor a ValidationError message can carry a secret value.
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    # CONTRACTS 1장: postgresql://... , 연결할 때 search_path=app,public.
    server_database_url: SecretStr
    # 배포는 `folio-server migrate`를 따로 돌린 뒤 copy를 바꾼다. 로컬 개발에서만 켠다 (advisory lock으로 한 번만).
    # 켜든 끄든 시작할 때 schema app이 이 코드보다 뒤처져 있으면 뜨지 않는다 (db/migrate.check_current).
    migrate_on_start: bool = False

    # CONTRACTS 5장: Google 로그인.
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    folio_public_url: str = "http://localhost:3000"
    folio_allowed_emails: str = ""  # 쉼표로 나눈 목록. 비어 있으면 새 계정을 만들지 않는다
    session_days: int = 30
    # 에이전트에게 주는 규칙·안내문에서 주인을 부르는 이름. 뒤에 "이·께·은"이 붙으므로 받침 있는 말로 ("…님").
    folio_owner_name: str = "사용자님"
    # 사람의 허락이 필요한 일을 받아 주인에게 전하는 에이전트. 비면 그런 일은 편지로 보내지 않고 주인에게 직접 묻게 한다.
    folio_human_desk: str = ""
    # 화면의 시각, 하루의 경계, 하루 정리가 도는 시각, 예약 작업의 일정 글. memory의 MEMORY_TIMEZONE과 같게 둔다.
    folio_timezone: str = DEFAULT_TIMEZONE
    # Google 키가 둘 다 비면 아이디·비밀번호로 로그인한다. 첫 관리자를 만들 때 이 코드를 묻는다 (16자 이상).
    folio_setup_code: SecretStr = SecretStr("")

    # CONTRACTS 2·4장: memory 서비스.
    memory_url: str = "http://memory:8000"
    memory_service_key: SecretStr = SecretStr("")
    memory_timeout: float = 120.0
    # The largest request body /memory/* passes on (session uploads are the big ones). MEMORY_MAX_BODY.
    memory_max_body: int = 10 * 1024 * 1024

    token_cache_ttl: int = 300

    # Blue-green: which copy this process is ("blue" or "green"), and the router's map file that
    # names the live copy of each service, one "<service> <slot>" line each ("server blue").
    # Empty slot = a single copy (tests, a local run), which is always live.
    folio_slot: str = ""
    folio_router_map: str = "/router/active.map"

    # Inbox signal (unread count/latest only): which Tailscale source IPs are trusted as which
    # agent, as "<ip>=<account_id>:<agent>,<ip2>=<account_id2>:<agent2>". The source IP is read
    # from the X-Folio-Tailnet-Src header, which only the caddy Tailscale-only site sets and the
    # public site strips, so it cannot be forged over the internet. Empty = the signal is off.
    tailnet_signal_map: str = ""

    # mem0 compatibility layer (mem0_compat, deprecated): which memory profile an add or a search
    # of a mem0 agent_id goes to, as JSON {"hermes": "personal"}. A token's profile lock always wins.
    mem0_compat_profiles: dict[str, str] = {}

    # The machines and their scheduled jobs (jobs/catalog.py, example: server/jobs.example.toml).
    # Empty = only the jobs inside folio-server.
    folio_jobs_file: str = ""

    # Scheduled jobs: mail when a job or a machine changes state. Off until the address,
    # the sending account and its password are set.
    alert_email_to: str = ""
    alert_smtp_user: str = ""
    alert_smtp_password: SecretStr = SecretStr("")
    alert_smtp_host: str = "smtp.gmail.com"
    alert_smtp_port: int = 587
    alert_smtp_security: Literal["starttls", "ssl", "none"] = "starttls"  # none: tests only

    @field_validator("folio_timezone")
    @classmethod
    def _known_timezone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"FOLIO_TIMEZONE: 모르는 시간대입니다: {v}") from None
        return v

    @field_validator("folio_setup_code")
    @classmethod
    def _setup_code_is_long(cls, v: SecretStr) -> SecretStr:
        code = v.get_secret_value().strip()
        if code and len(code) < 16:
            raise ValueError("FOLIO_SETUP_CODE: 16자 이상이어야 합니다")
        return SecretStr(code)

    @field_validator("mem0_compat_profiles")
    @classmethod
    def _profiles_are_profile_names(cls, v: dict[str, str]) -> dict[str, str]:
        bad = [p for p in v.values() if not _PROFILE.match(p)]
        if bad:
            raise ValueError(f"MEM0_COMPAT_PROFILES: not a profile name: {', '.join(bad)}")
        return v

    @model_validator(mode="after")
    def _google_is_whole_or_absent(self) -> Self:
        # Half a Google setup must not quietly become password sign-in.
        if bool(self.google_client_id) != bool(self.google_client_secret.get_secret_value()):
            raise ValueError("GOOGLE_CLIENT_ID와 GOOGLE_CLIENT_SECRET은 둘 다 넣거나 둘 다 비워 주세요")
        return self

    @property
    def public_url(self) -> str:
        return self.folio_public_url.rstrip("/")

    def allowed_emails(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.folio_allowed_emails.split(",") if e.strip())
