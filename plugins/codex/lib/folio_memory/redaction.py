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
    ("folio", re.compile(r"\b(?:folio_[A-Za-z0-9]{40,}|fm_[A-Za-z0-9_\-]{40,})")),
    ("stripe", re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("webhook_secret", re.compile(r"\bwhsec_[A-Za-z0-9+/=_\-]{20,}")),
    ("gitlab", re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}")),
    ("npm", re.compile(r"\bnpm_[A-Za-z0-9]{36,}")),
    ("huggingface", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("onepassword", re.compile(r"\bops_[A-Za-z0-9_\-]{40,}")),
    ("doppler", re.compile(r"\bdp\.(?:pt|st|ct|sa|scim|audit)\.[A-Za-z0-9._\-]{30,}")),
    ("google_oauth", re.compile(r"\bGOCSPX-[A-Za-z0-9_\-]{20,}")),
    ("bearer", re.compile(r"(?i)(authorization:\s*bearer\s+)[A-Za-z0-9._\-]{16,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("url_password", re.compile(r"(\b[a-z][a-z0-9+.\-]{0,30}://[^\s:/@]+:)[^\s@/]{3,}(@)")),
    # 이름 앞뒤에 낱말이 붙어도 가린다: SERVER_DB_PASSWORD=, AWS_SECRET_ACCESS_KEY=, clientSecret:, SECRET_KEY=
    (
        "assignment",
        re.compile(
            r"(?i)\b([\w\-]{0,60}?(?:api[_-]?key|secret|token|password|passwd|access[_-]?key)(?:[_-]?(?:key|value))?"
            r"[\"']?\s*[:=]\s*[\"']?)[^\s\"',;]{8,}"
        ),
    ),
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
