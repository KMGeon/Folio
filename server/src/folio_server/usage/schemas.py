"""`GET /api/usage`: memory's AI call records, passed on as memory gives them."""

from pydantic import BaseModel


class UsageRow(BaseModel):
    """AI calls of one day, provider, model and purpose."""

    day: str
    provider: str
    model: str
    purpose: str
    calls: int
    input_tokens: int | None
    output_tokens: int | None
    rate_limited: int | None
    avg_latency_ms: float | None


class JobCount(BaseModel):
    kind: str
    status: str
    n: int


class Usage(BaseModel):
    usage: list[UsageRow]
    jobs: list[JobCount]
