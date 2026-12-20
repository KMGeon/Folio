"""Usage: memory keeps the AI call records (metering); the server only reads them."""

from __future__ import annotations

from pydantic import ValidationError

from folio_server.auth.principal import Principal
from folio_server.memory_gateway.service import MEMORY_API, MemoryClient, MemoryUnavailable
from folio_server.usage.schemas import Usage


async def read_usage(memory: MemoryClient, p: Principal, days: int) -> Usage:
    """Memory's answer, checked against the shape this route promises; anything else is a 502."""
    status, data = await memory.call_json(p, "GET", f"{MEMORY_API}/usage", params={"days": days}, timeout_s=30.0)
    if status != 200 or not isinstance(data, dict):
        raise MemoryUnavailable(502, f"기억 서버가 사용량을 주지 않았습니다 (HTTP {status})")
    try:
        return Usage.model_validate(data)
    except ValidationError:
        raise MemoryUnavailable(502, "기억 서버의 사용량 모양이 약속과 다릅니다") from None
