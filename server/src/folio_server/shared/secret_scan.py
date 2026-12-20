"""Finds text that looks like a credential, so the library never stores one."""

import re
from dataclasses import dataclass

# (label shown to the user, pattern). Patterns need a long random-looking tail so
# prose that merely mentions "sk-" or "token" does not trip them.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("개인키", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("folio 토큰", re.compile(r"\bfolio_[A-Za-z0-9]{40,}")),
    ("OpenAI·Anthropic 키", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}")),
    ("GitHub 토큰", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})")),
    ("AWS 키", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack 토큰", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("Google API 키", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Supabase 비밀 키", re.compile(r"\bsb_secret_[A-Za-z0-9_-]{20,}")),
    ("mem0 키", re.compile(r"\bm0-[A-Za-z0-9]{30,}")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]


@dataclass(frozen=True)
class SecretHit:
    file: str
    line: int
    label: str


def find_secret(files: list[tuple[str, str]]) -> SecretHit | None:
    """The first credential-looking string in (name, body) pairs, or None."""
    for name, body in files:
        for number, line in enumerate(body.splitlines(), start=1):
            for label, pattern in _PATTERNS:
                if pattern.search(line):
                    return SecretHit(file=name, line=number, label=label)
    return None
