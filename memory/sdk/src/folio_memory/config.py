"""접속 설정: 인자 > 환경 변수 > 설정 파일(~/.config/folio-memory/config.json).

설정 파일의 칸
- `url`        memory 주소. server를 거치면 `https://<도메인>/memory`, 개발 때 memory에 바로 붙으면 `http://127.0.0.1:8890`.
- `server_url` server 뿌리 주소 `https://<도메인>`. 우편함(`/mcp/inbox*`)이 여기 있다. 없으면 우편함을 쓰지 않는다.
- `api_key`    server 토큰 (memory에 바로 붙을 때는 memory 키).
- `profile`, `timeout`

`server_url`이 없는 옛 설정 파일은 기억 기능만 그대로 쓴다. 우편함을 켜려면
`folio-memory set-server https://<도메인>` (키는 다시 묻지 않는다) 또는 `folio-memory login --server https://<도메인>`.
`url`에서 `server_url`을 짐작해 만들지 않는다.

키는 설정 파일(권한 600)이나 환경 변수에만 둔다. 화면에 찍지 않는다.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_URL = "http://127.0.0.1:8890"
DEFAULT_TIMEOUT = 10.0
# server가 memory를 넘겨주는 경로 (docs/CONTRACTS.md 4장: `/memory/{path}` → memory `/{path}`).
MEMORY_MOUNT = "/memory"


def config_path() -> Path:
    base = os.environ.get("FOLIO_MEMORY_CONFIG")
    if base:
        return Path(base).expanduser()
    root = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(root) / "folio-memory" / "config.json"


def _clean(url: str | None) -> str | None:
    return url.strip().rstrip("/") or None if url else None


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

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def inbox_configured(self) -> bool:
        return bool(self.api_key and self.server_url)


def read_file() -> dict:
    try:
        data = json.loads(config_path().read_text("utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load_config(
    url: str | None = None,
    api_key: str | None = None,
    profile: str | None = None,
    timeout: float | None = None,
    server_url: str | None = None,
) -> Config:
    f = read_file()
    return Config(
        url=_clean(url or os.environ.get("FOLIO_MEMORY_URL") or f.get("url")) or DEFAULT_URL,
        api_key=api_key or os.environ.get("FOLIO_MEMORY_API_KEY") or f.get("api_key"),
        profile=profile or os.environ.get("FOLIO_MEMORY_PROFILE") or f.get("profile"),
        timeout=float(timeout or os.environ.get("FOLIO_MEMORY_TIMEOUT") or f.get("timeout") or DEFAULT_TIMEOUT),
        server_url=_clean(server_url or os.environ.get("FOLIO_MEMORY_SERVER_URL") or f.get("server_url")),
    )


def _write(data: dict) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.chmod(path, 0o600)
    return path


def save_config(url: str, api_key: str, profile: str | None = None, server_url: str | None = None) -> Path:
    """설정 파일을 새로 쓴다 (login)."""
    data: dict = {"url": _clean(url), "api_key": api_key}  # allow-secret
    if server_url:
        data["server_url"] = _clean(server_url)
    if profile:
        data["profile"] = profile
    return _write(data)


def update_config(**fields: str | None) -> Path:
    """있는 설정 파일에 칸만 고쳐 쓴다 (키는 건드리지 않는다). 값이 None이면 그 칸을 지운다."""
    data = read_file()
    for k, v in fields.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = _clean(v) if k.endswith("url") else v
    return _write(data)
