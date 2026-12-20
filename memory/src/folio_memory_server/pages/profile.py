"""profile 결정: 잠금 키 > 요청 profile > repo 규칙."""

from __future__ import annotations

import fnmatch

from folio_memory_server.config import PROFILE_RE


class ProfileError(ValueError):
    pass


def check(profile: str) -> str:
    if not PROFILE_RE.match(profile or ""):
        raise ProfileError(f"invalid profile: {profile!r}")
    return profile


def from_repo(repo: str | None, patterns: tuple[str, ...]) -> str:
    name = (repo or "").strip().lower().rstrip("/").split("/")[-1]
    if name.endswith(".git"):
        name = name[:-4]
    if name and any(fnmatch.fnmatch(name, p) for p in patterns):
        return "work"
    return "personal"


def resolve(key_profile: str | None, requested: str | None, repo: str | None, patterns: tuple[str, ...]) -> str:
    if key_profile:
        return key_profile
    if requested:
        return check(requested)
    return from_repo(repo, patterns)
