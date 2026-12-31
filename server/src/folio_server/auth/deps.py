"""Who is calling: FastAPI dependencies for tokens, browser sessions and the Tailscale signal."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request

from folio_server.agents.service import AgentRefused, Agents
from folio_server.auth.principal import Principal
from folio_server.auth.rbac import permits
from folio_server.auth.session import COOKIE
from folio_server.auth.token_auth import RETRY_AFTER_SECONDS, AuthError, extract_token
from folio_server.auth.tokens import SCOPE_JOBS_REPORT, SCOPE_MEMORY
from folio_server.shared.errors import StoreUnavailable

# What a caller says about itself. Never X-Folio-*: those are only the server's own word to memory.
AGENT_HEADER = "x-agent-id"
TOOL_HEADER = "x-agent-tool"
STATE_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _http_error(e: AuthError) -> HTTPException:
    return HTTPException(status_code=e.status, detail=e.detail, headers=e.headers or None)


@contextmanager
def _agent_errors() -> Iterator[None]:
    try:
        yield
    except AgentRefused as e:
        raise HTTPException(status_code=e.status, detail=e.detail) from None
    except StoreUnavailable:
        raise HTTPException(
            status_code=503, detail="인증 서버에 연결할 수 없습니다", headers={"Retry-After": RETRY_AFTER_SECONDS}
        ) from None


# Set by caddy's Tailscale-only site to the real peer IP, and stripped by the public site, so a
# request that still carries it reached folio over the tailnet, not the public internet.
_TAILNET_SRC_HEADER = "x-folio-tailnet-src"


def parse_tailnet_signal_map(raw: str) -> dict[str, tuple[str, str]]:
    """ "<ip>=<account_id>:<agent>,..." -> {ip: (account_id, agent)}. Malformed items are dropped."""
    out: dict[str, tuple[str, str]] = {}
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        ip, eq, rest = item.partition("=")
        account, colon, agent = rest.partition(":")
        ip, account, agent = ip.strip(), account.strip(), agent.strip()
        if eq and colon and ip and account and agent:
            out[ip] = (account, agent)
    return out


async def signal_principal(request: Request) -> Principal:
    """A named agent trusted by its Tailscale source IP, for the read-only inbox signal only.
    No token is needed, and the agent gets only the unread count and the newest letter's id,
    sender and time — never bodies, sending or marking read, which still require a token."""
    mapping = getattr(request.app.state, "tailnet_signal", {})
    src = request.headers.get(_TAILNET_SRC_HEADER, "").strip()
    entry = mapping.get(src) if src else None
    if entry is None:
        raise HTTPException(status_code=403, detail="등록된 Tailscale 기기에서만 쓸 수 있는 주소입니다")
    account_id, agent = entry
    agents: Agents = request.app.state.agents
    with _agent_errors():
        await agents.refuse_retired(account_id, agent)
    return Principal(
        account_id=account_id,
        handle="tailnet",
        role="member",
        via="tailnet",
        scopes=frozenset({SCOPE_MEMORY}),
        agent=agent,
    )


def _origin_of(value: str) -> str | None:
    parts = urlsplit(value.strip())
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}"


def same_origin(request: Request) -> bool:
    """A cookie-carried state change must come from folio's own pages (CONTRACTS 5장).

    `Origin` decides; without it (some older browsers on same-origin requests) `Referer` does.
    Neither present is refused.
    """
    expected = _origin_of(request.app.state.settings.public_url)
    origin = request.headers.get("origin")
    if origin is not None:
        return origin != "null" and _origin_of(origin) == expected
    referer = request.headers.get("referer")
    return referer is not None and _origin_of(referer) == expected


async def agent_principal(request: Request) -> Principal:
    """The token alone. Its agent is only the pinned name; memory_agent settles which agent the request is."""
    auth = request.app.state.token_auth
    try:
        return await auth.authenticate(extract_token(request.headers))
    except AuthError as e:
        raise _http_error(e) from None


async def cookie_principal(request: Request) -> Principal:
    """The signed-in browser. State changes also need folio's own Origin."""
    raw = request.cookies.get(COOKIE)
    try:
        principal = await request.app.state.session_auth.authenticate(raw)
    except AuthError as e:
        raise _http_error(e) from None
    if request.method in STATE_CHANGING and not same_origin(request):
        raise HTTPException(status_code=403, detail="다른 사이트에서 온 요청은 받지 않습니다")
    return principal


async def session_principal(request: Request) -> Principal:
    return await cookie_principal(request)


async def any_principal(request: Request) -> Principal:
    """A token when the request carries one, otherwise the browser session (the memory gateway)."""
    if extract_token(request.headers) is not None:
        return await memory_agent(request, await agent_principal(request))
    return await cookie_principal(request)


async def memory_agent(request: Request, p: Principal = Depends(agent_principal)) -> Principal:
    """A token that may read and write memories (every token made before scopes has it), as the agent this request is.

    Tokens are cached and one token may serve many agents, so the agent is settled here for every request.
    """
    if SCOPE_MEMORY not in p.scopes:
        raise HTTPException(status_code=403, detail="이 토큰에는 기억 권한이 없습니다")
    agents: Agents = request.app.state.agents
    says, tool = request.headers.getlist(AGENT_HEADER), request.headers.get(TOOL_HEADER)
    with _agent_errors():
        name = await agents.resolve(p.account_id, p.token_id, p.agent, says, tool)
    return replace(p, agent=name)


def jobs_agent(p: Principal = Depends(agent_principal)) -> Principal:
    """A token that reports scheduled job runs. The jobs are the server's, so admins only."""
    if p.via != "token" or SCOPE_JOBS_REPORT not in p.scopes:
        raise HTTPException(status_code=403, detail="이 토큰에는 작업 보고 권한이 없습니다")
    if not permits(p.role, "system:manage"):
        raise HTTPException(status_code=403, detail="관리자 계정의 토큰만 작업을 보고할 수 있습니다")
    return p


def account_owner(p: Principal = Depends(session_principal)) -> Principal:
    """A signed-in browser session of a real account (never a token)."""
    if p.via != "session":
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    return p


def require_admin(p: Principal = Depends(session_principal)) -> Principal:
    if not permits(p.role, "system:manage"):
        raise HTTPException(status_code=403, detail="관리자만 사용할 수 있습니다")
    return p
