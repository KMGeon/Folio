from dataclasses import dataclass
from typing import Literal

from folio_server.auth.rbac import Role


@dataclass(frozen=True)
class Principal:
    account_id: str
    handle: str
    role: Role
    via: Literal["token", "session", "tailnet"]
    token_id: str | None = None
    # What a token may do ("memory", "jobs:report"). Empty for browser sessions.
    scopes: frozenset[str] = frozenset()
    # The agent: the name the token is pinned to, or the one the request said (auth/deps.py memory_agent).
    # None for sessions and requests that say no name.
    agent: str | None = None
    # memory 서비스 쪽 계정 문자열 (accounts.memory_account). CONTRACTS 2장 X-Folio-Account.
    memory_account: str = ""
    # 토큰이 잠긴 memory profile. 세션은 잠기지 않는다.
    profile: str | None = None
    reads_shared: bool = True
    inject_briefs: bool = True
    email: str | None = None
    # Google 프로필 사진 주소 (세션만). 화면 오른쪽 위 계정 동그라미.
    picture_url: str | None = None
