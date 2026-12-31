"""Answers of the web inbox routes (`/api/inbox/*`), as the OpenAPI document (and the web) see them."""

from typing import Any, Literal

from pydantic import BaseModel, Field

ReadVia = Literal["pull", "webhook", "web"]
# How letters reach an agent, as the address book tells it (router.receive_style).
Receives = Literal["webhook", "pull", "search", "unknown"]


class MessageOut(BaseModel):
    id: int
    from_agent: str
    to_agent: str
    body: str
    payload: dict[str, Any]
    created_at: str
    read_at: str | None
    read_via: ReadVia | None


class MessagesPage(BaseModel):
    messages: list[MessageOut] = Field(description="Newest first")
    has_more: bool


class WebhookOut(BaseModel):
    url: str
    created_at: str
    last_status: int | None
    last_delivered_at: str | None


class AgentCard(BaseModel):
    name: str
    is_me: bool
    role: str
    receives: Receives
    reply_speed: str
    token_count: int
    last_used_at: str | None
    unread: int
    sent: int
    received: int
    version: str | None = Field(default=None, description="The plugin version the agent last reported")
    handoff_version: int | None = Field(default=None, description="The instructions version the agent set itself up from")
    checked_at: str | None = Field(default=None, description="When the agent last reported")
    check_ok: bool | None = None
    check_detail: str | None = None
    webhook: WebhookOut | None
    retired: bool = Field(default=False, description="Switched off by the owner: no letters, no requests")
    last_seen_at: str | None = Field(default=None, description="When a request last came as this agent")
    tool: str | None = Field(default=None, description="The program it last said it runs in")
    last_token: str | None = Field(default=None, description="The name of the token it last used, revoked or not")
    registered: bool = Field(
        default=True,
        description="In the agent table, switched off or not: it can be retired and restored. "
        "False for a name that is left only in letters. Defaults to true: a card is an agent unless it says otherwise",
    )


class AgentState(BaseModel):
    """The answer to making an agent and switching it off or on."""

    name: str
    retired: bool


class Link(BaseModel):
    from_: str = Field(alias="from")
    to: str
    count: int
    last_at: str


class AgentsOverview(BaseModel):
    agents: list[AgentCard]
    links: list[Link]


class ProfileOut(BaseModel):
    agent: str
    role: str
    receives: str | None
    updated_at: str
    updated_by: str
    version: str | None = None
    handoff_version: int | None = None
    checked_at: str | None = None
    check_ok: bool | None = None
    check_detail: str | None = None


class ReleaseOut(BaseModel):
    """The versions the owner wants every agent on. All null before the first [모두 업데이트]."""

    plugin_version: str | None
    handoff_version: int | None
    released_at: str | None
    released_by: str | None
    latest_plugin_version: str = Field(description="The newest plugin version this server knows")


class WebhookCreated(BaseModel):
    """The new secret is in this answer only."""

    agent: str
    url: str
    created_at: str
    secret: str


class WebhookTestResult(BaseModel):
    ok: bool
    status: int | None
    detail: str
