"""Answers of the sign-in and token routes, as the OpenAPI document (and the web) see them."""

from typing import Literal

from pydantic import BaseModel

Role = Literal["master", "admin", "member"]


class Site(BaseModel):
    """How this server speaks of its owner, and its clock."""

    owner_name: str
    human_desk: str | None
    timezone: str


class Me(BaseModel):
    """`GET /api/me`: the account behind the session cookie."""

    account_id: str
    handle: str
    role: Role
    email: str | None
    picture_url: str | None = None
    site: Site


class LoginMethods(BaseModel):
    """`GET /api/auth/methods`: which sign-in the screen offers. Password sign-in is there only without Google."""

    google: bool
    password: bool
    setup_required: bool


class TokenInfo(BaseModel):
    """One API token, never its raw text."""

    id: str
    name: str
    agent: str | None
    prefix: str
    created_at: str
    last_used_at: str | None
    scopes: list[str]
    profile: str | None
    reads_shared: bool
    inject_briefs: bool


class CreatedToken(TokenInfo):
    """The answer to creating a token: the raw text, shown this once only."""

    token: str
