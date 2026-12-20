"""Talking to the memory service as Folio's server (CONTRACTS 2장).

Every call carries `X-Folio-Service-Key` and the caller's account, so memory trusts the account
headers only from here. Headers a caller sent under `X-Folio-*` never pass through.
"""

from __future__ import annotations

from typing import Any

import httpx

from folio_server.auth.principal import Principal
from folio_server.auth.rbac import permits

# Where memory serves its memory API (the SDK's paths: memory/sdk/src/folio_memory/client.py).
MEMORY_API = "/api/memory"

SERVICE_KEY = "X-Folio-Service-Key"
FOLIO_PREFIX = "x-folio-"


class MemoryUnavailable(Exception):
    """memory did not answer (down, timed out) or answered something that is not JSON."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def principal_headers(p: Principal, service_key: str) -> dict[str, str]:
    h = {SERVICE_KEY: service_key, "X-Folio-Account": p.memory_account or p.handle}
    if p.token_id:
        h["X-Folio-Key-Id"] = p.token_id
    if p.profile:
        h["X-Folio-Profile-Lock"] = p.profile
    if p.agent:
        h["X-Folio-Agent"] = p.agent
    h["X-Folio-Reads-Shared"] = "1" if p.reads_shared else "0"
    h["X-Folio-Inject-Briefs"] = "1" if p.inject_briefs else "0"
    if permits(p.role, "system:manage") and p.via in ("session", "token"):
        # Admin rights in memory follow the account's role, for its tokens too (as with mem0 before).
        h["X-Folio-Admin"] = "1"
    return h


def timeout(total: float) -> httpx.Timeout:
    return httpx.Timeout(total, connect=5.0, pool=5.0)


class MemoryClient:
    def __init__(self, http: httpx.AsyncClient, base_url: str, service_key: str, total_timeout: float):
        self.http = http
        self.base = base_url.rstrip("/")
        self._key = service_key
        self.timeout = timeout(total_timeout)

    def headers(self, p: Principal) -> dict[str, str]:
        return principal_headers(p, self._key)

    async def call_json(
        self,
        p: Principal,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        timeout_s: float | None = None,
    ) -> tuple[int, Any]:
        """One JSON call to memory as `p`. (status, decoded body or None)."""
        try:
            resp = await self.http.request(
                method,
                self.base + path,
                json=json,
                params=params,
                headers=self.headers(p),
                timeout=timeout(timeout_s) if timeout_s else self.timeout,
            )
        except httpx.TimeoutException:
            raise MemoryUnavailable(504, "기억 서버 응답이 너무 늦습니다") from None
        except httpx.RequestError:
            raise MemoryUnavailable(502, "기억 서버에 연결할 수 없습니다") from None
        if not resp.content:
            return resp.status_code, None
        try:
            return resp.status_code, resp.json()
        except ValueError:
            raise MemoryUnavailable(502, "기억 서버 응답을 이해할 수 없습니다") from None
