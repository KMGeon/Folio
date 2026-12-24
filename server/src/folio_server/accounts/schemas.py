"""Answers of the account routes."""

from pydantic import BaseModel

from folio_server.auth.schemas import Role


class AccountOut(BaseModel):
    id: str
    handle: str
    role: Role
    disabled: bool
    has_password: bool
