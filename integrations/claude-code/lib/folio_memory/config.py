"""접속 설정: 인자 > 환경 변수 > 설정 파일(~/.config/folio-memory/config.json).

설정 파일의 칸
- `url`        memory 주소. server를 거치면 `https://<도메인>/memory`, 개발 때 memory에 바로 붙으면 `http://127.0.0.1:8890`.
- `server_url` server 뿌리 주소 `https://<도메인>`. 우편함(`/mcp/inbox*`)이 여기 있다. 없으면 우편함을 쓰지 않는다.
- `api_key`    server 토큰 (memory에 바로 붙을 때는 memory 키).
- `agent`      이 기기의 에이전트 이름 (예: laptop). 우편함 주소이자 브리프 칸 이름이다. 없으면 토큰에 고정된 이름이 쓰인다.
- `profile`, `timeout`

`server_url`이 없으면 기억 기능만 쓴다. 우편함을 켜려면
`folio-memory set-server https://<도메인>` (키는 다시 묻지 않는다) 또는 `folio-memory login --server https://<도메인>`.
`url`에서 `server_url`을 짐작해 만들지 않는다.

키는 설정 파일(권한 600)이나 환경 변수에만 둔다. 화면에 찍지 않는다.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_URL = "http://127.0.0.1:8890"  # memory만 따로 띄운 개발용 주소
DEFAULT_TIMEOUT = 10.0
# server가 memory를 넘겨주는 경로 (docs/CONTRACTS.md 4장: `/memory/{path}` → memory `/{path}`).
MEMORY_MOUNT = "/memory"
# server가 받는 에이전트 이름과 같은 규칙 (docs/CONTRACTS.md 4장).
AGENT_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
RESERVED_AGENTS = ("me", "shared")
AGENT_NAME_RULE = "에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다 (예: laptop). 'me'와 'shared'는 쓸 수 없습니다"


def config_path() -> Path:
    base = os.environ.get("FOLIO_MEMORY_CONFIG")
    if base:
        return Path(base).expanduser()
    root = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(root) / "folio-memory" / "config.json"


def _clean(url: str | None) -> str | None:
    return url.strip().rstrip("/") or None if url else None


def check_agent_name(name: str) -> str:
    """저장해도 되는 에이전트 이름. 아니면 고치는 법을 담은 ValueError."""
    name = name.strip()
    if not AGENT_NAME.fullmatch(name) or name in RESERVED_AGENTS:
        raise ValueError(AGENT_NAME_RULE)
    return name


def memory_url_of(server_url: str) -> str:
    """server 뿌리 주소 → 그 server가 넘겨주는 memory 주소."""
    root = _clean(server_url)
    if not root:
        raise ValueError("server_url is empty")
    return root + MEMORY_MOUNT


@dataclass(frozen=True)
class Config:
    url: str
    api_key: str | None
    profile: str | None = None
    timeout: float = DEFAULT_TIMEOUT
    server_url: str | None = None
    agent: str | None = None  # 모든 요청에 싣는 에이전트 이름
    agent_source: str | None = None  # 그 이름이 온 곳: "argument" · "env" · "file"
    tool: str | None = None  # 이 프로세스가 도는 도구 (claude-code, cli, mcp …). 파일에 저장하지 않는다

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def inbox_configured(self) -> bool:
        return bool(self.api_key and self.server_url)


class ConfigFileError(ValueError):
    """설정 파일이 있는데 읽지 못한다. 무엇이 틀렸는지와 고치는 법을 담는다."""

    def __init__(self, path: Path, why: str):
        super().__init__(f"설정 파일 {path}을(를) 읽을 수 없습니다: {why}. 파일을 고치거나, 지우고 folio-memory login을 다시 해 주세요")


def saved_fields() -> dict:
    """설정 파일의 칸. 파일이 없으면 빈 것이고, 있는데 읽지 못하면 ConfigFileError."""
    path = config_path()
    try:
        text = path.read_text("utf-8")
        data = json.loads(text)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        if e.doc.startswith("\ufeff"):
            raise ConfigFileError(path, "맨 앞에 보이지 않는 글자(BOM)가 있습니다. 편집기에서 BOM 없는 UTF-8로 저장하세요") from None
        where = f"{e.lineno}번째 줄 {e.colno}번째 글자"
        raise ConfigFileError(path, f"{where}에서 JSON 모양이 틀립니다 (남은 쉼표나 빠진 따옴표를 보세요)") from None
    except UnicodeDecodeError:
        raise ConfigFileError(path, "UTF-8 글이 아닙니다") from None
    except OSError as e:
        raise ConfigFileError(path, e.strerror or type(e).__name__) from None
    if not isinstance(data, dict):
        raise ConfigFileError(path, "전체가 { } 로 싸여 있지 않습니다")
    return data


def read_file() -> dict:
    """읽기만 하는 곳(훅)은 파일이 깨져도 멈추지 않는다."""
    try:
        return saved_fields()
    except ConfigFileError:
        return {}


def _agent(argument: str | None, saved: object) -> tuple[str | None, str | None]:
    """(에이전트 이름, 온 곳). 형식은 저장할 때와 server가 본다: 토큰에 고정된 옛 이름은 형식이 달라도 쓸 수 있다."""
    for source, value in (("argument", argument), ("env", os.environ.get("FOLIO_MEMORY_AGENT")), ("file", saved)):
        name = str(value or "").strip()
        if name:
            return name, source
    return None, None


def load_config(
    url: str | None = None,
    api_key: str | None = None,
    profile: str | None = None,
    timeout: float | None = None,
    server_url: str | None = None,
    agent: str | None = None,
    tool: str | None = None,
    saved: dict | None = None,
) -> Config:
    """saved: 이미 읽은 설정 파일의 칸. 주지 않으면 여기서 읽는다."""
    f = read_file() if saved is None else saved
    name, source = _agent(agent, f.get("agent"))
    return Config(
        url=_clean(url or os.environ.get("FOLIO_MEMORY_URL") or f.get("url")) or DEFAULT_URL,
        api_key=api_key or os.environ.get("FOLIO_MEMORY_API_KEY") or f.get("api_key"),
        profile=profile or os.environ.get("FOLIO_MEMORY_PROFILE") or f.get("profile"),
        timeout=float(timeout or os.environ.get("FOLIO_MEMORY_TIMEOUT") or f.get("timeout") or DEFAULT_TIMEOUT),
        server_url=_clean(server_url or os.environ.get("FOLIO_MEMORY_SERVER_URL") or f.get("server_url")),
        agent=name,
        agent_source=source,
        tool=tool,
    )


def reload_config(using: Config) -> Config:
    """오래 떠 있는 프로세스가 지금 설정을 다시 읽는다. 파일을 읽지 못하면(고치는 중 등) 쓰던 설정을 그대로 쓴다."""
    try:
        return load_config(tool=using.tool, saved=saved_fields())
    except ConfigFileError:
        return using


def _write(data: dict) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.chmod(path, 0o600)
    return path


def save_config(url: str, api_key: str, profile: str | None = None, server_url: str | None = None, agent: str | None = None) -> Path:
    """주소와 키를 저장한다 (login). 주지 않은 profile·agent와 나머지 칸은 파일에 있던 대로 둔다."""
    fields = {"url": url, "api_key": api_key, "server_url": server_url or None}  # allow-secret
    if profile:
        fields["profile"] = profile
    if agent is not None:
        fields["agent"] = agent
    return update_config(**fields)


def update_config(**fields: str | None) -> Path:
    """있는 설정 파일에 칸만 고쳐 쓴다 (키는 건드리지 않는다). 값이 None이면 그 칸을 지운다.

    에이전트 이름의 형식이 틀리거나 있는 파일을 읽지 못하면 아무것도 쓰지 않고 ValueError."""
    data = saved_fields()
    for k, v in fields.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = _clean(v) if k.endswith("url") else check_agent_name(v) if k == "agent" else v
    return _write(data)
