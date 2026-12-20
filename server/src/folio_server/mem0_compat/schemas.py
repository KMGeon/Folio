"""The mem0 Platform request bodies this layer accepts (mem0ai 2.x MemoryClient)."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Message(BaseModel):
    model_config = ConfigDict(extra="allow")
    role: str = "user"
    # A string, or a list of parts ({"type": "text", "text": ...}) as chat APIs send them.
    content: str | list[Any]


class AddIn(BaseModel):
    """POST /v3/memories/add/: {messages, user_id?, agent_id?, run_id?, app_id?, metadata?, infer?, ...}."""

    model_config = ConfigDict(extra="allow")
    messages: list[Message] = Field(min_length=1)
    user_id: str | None = None
    agent_id: str | None = None
    run_id: str | None = None
    app_id: str | None = None
    metadata: dict[str, Any] | None = None


class SearchIn(BaseModel):
    """POST /v3/memories/search/: {query, filters?, top_k?, threshold?, rerank?, ...}."""

    model_config = ConfigDict(extra="allow")
    query: str = Field(min_length=1, max_length=4000)
    filters: dict[str, Any] = Field(default_factory=dict)
    top_k: int = Field(10, ge=1, le=1000)
    threshold: float | None = Field(None, ge=0.0, le=1.0)
    rerank: bool | None = None
