"""Central role-to-permission policy. Unknown roles have no permissions."""

from typing import Literal

Role = Literal["master", "admin", "member"]
Permission = Literal["memory:all", "system:manage", "accounts:manage"]

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "master": frozenset({"memory:all", "system:manage", "accounts:manage"}),
    "admin": frozenset({"memory:all", "system:manage"}),
    "member": frozenset(),
}


def permits(role: str, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
