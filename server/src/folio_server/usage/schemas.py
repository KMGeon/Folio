"""`GET /api/usage`: memory's AI call records, passed on as memory gives them.
`GET /api/usage/agents`: how each agent uses the memory, with what the server knows about the agent added."""

from pydantic import BaseModel, Field


class UsageRow(BaseModel):
    """AI calls of one day, provider, model and purpose."""

    day: str
    provider: str
    model: str
    purpose: str
    calls: int
    input_tokens: int | None = Field(description="All the tokens the calls read, cached or not")
    output_tokens: int | None
    cache_read_tokens: int | None = Field(default=None, description="The part of input_tokens read from the provider's cache")
    cache_write_tokens: int | None = Field(default=None, description="The part of input_tokens written to the provider's cache")
    rate_limited: int | None
    avg_latency_ms: float | None
    input_usd: float | None = Field(description="Estimated from the public price. Null when the price is not known")
    output_usd: float | None


class JobCount(BaseModel):
    kind: str
    status: str
    n: int


class DreamCost(BaseModel):
    profile: str
    calls: int
    usd: float | None


class Usage(BaseModel):
    usage: list[UsageRow]
    jobs: list[JobCount]
    first_day: str | None = Field(description="The day of the account's first AI call")
    dream_by_profile: list[DreamCost] = Field(description="The costliest first")


class NoteFates(BaseModel):
    """Where the memories an agent saved went."""

    used: int = Field(description="Into a page")
    kept: int = Field(description="Set aside as a one-off")
    held: int
    unread: int = Field(description="Not read by the dream yet")


class RepoCount(BaseModel):
    repo: str
    n: int


class AgentTraces(BaseModel):
    """What memory recorded of one agent. The lists by day follow `days`."""

    agent: str | None = Field(description="Null for requests that said no name")
    tools: list[str] = Field(description="The programs it searched and saved from, the most used first")
    recalls: list[int]
    recalls_auto: int = Field(description="Searches a plugin made by itself at a question")
    recalls_found: int = Field(description="Searches that returned at least one memory")
    saved: list[int]
    sessions: list[int]
    sessions_total: int
    hours: list[int] = Field(description="Searches and saves by hour of the day, 24 numbers")
    notes: NoteFates
    repos: list[RepoCount]


class MemoryAgents(BaseModel):
    """memory `GET /api/memory/usage/agents`."""

    timezone: str
    days: list[str] = Field(min_length=1)
    recalls_since: str | None = Field(description="The day searches began to be recorded")
    agents: list[AgentTraces]


class AgentUsage(AgentTraces):
    letters: list[int] = Field(description="Letters it sent")
    tool: str | None = Field(description="The program it last said it runs in")
    last_seen_at: str | None
    retired: bool


class LetterCount(BaseModel):
    from_agent: str
    to_agent: str
    n: int


class AgentsUsage(BaseModel):
    timezone: str
    days: list[str]
    recalls_since: str | None
    agents: list[AgentUsage]
    letters: list[LetterCount]
