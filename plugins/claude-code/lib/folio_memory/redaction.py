"""비밀값 가리기 규칙. 서버(받을 때)와 플러그인(보내기 전) 양쪽이 이 파일 하나를 쓴다."""

from __future__ import annotations

import re

MASK = "[REDACTED]"

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("anthropic", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai", re.compile(r"sk-(?:proj-)?[A-Za-z0-9_\-]{20,}")),
    ("voyage", re.compile(r"\bpa-[A-Za-z0-9_\-]{30,}")),
    ("github", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}")),
    ("slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google_api", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("bearer", re.compile(r"(?i)(authorization:\s*bearer\s+)[A-Za-z0-9._\-]{16,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("url_password", re.compile(r"(\b[a-z][a-z0-9+.\-]*://[^\s:/@]+:)[^\s@/]{3,}(@)")),
    ("assignment", re.compile(r"(?i)\b((?:api[_-]?key|secret|token|password|passwd|access[_-]?key)[\"']?\s*[:=]\s*[\"']?)[^\s\"',;]{8,}")),
]


def redact(text: str) -> str:
    if not text:
        return text
    for name, pat in PATTERNS:
        if name in ("bearer", "assignment"):
            text = pat.sub(lambda m: m.group(1) + MASK, text)
        elif name == "url_password":
            text = pat.sub(lambda m: m.group(1) + MASK + m.group(2), text)
        else:
            text = pat.sub(MASK, text)
    return text
