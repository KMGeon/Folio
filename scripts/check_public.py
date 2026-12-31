#!/usr/bin/env python3
"""공개 저장소 검사: 실제 IP·이메일·비밀값 모양이 파일에 들어가지 않게 막는다.

    python scripts/check_public.py            # git 이 추적하는 파일 전체
    python scripts/check_public.py a.py b.md  # 주어진 파일만 (커밋 훅)

줄 끝에 'allow-public' 이 있으면 그 줄은 건너뛴다 (정말 공개해도 되는 값일 때만).
"""

from __future__ import annotations

import ipaddress
import re
import subprocess
import sys
from pathlib import Path

SKIP_SUFFIX = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf", ".lock", ".pdf", ".zst"}
SKIP_NAMES = {"pnpm-lock.yaml", "uv.lock", "package-lock.json"}
SKIP_DIRS = ("node_modules/", ".venv/", "integrations/claude-code/lib/", "integrations/codex/lib/", "integrations/antigravity/lib/", "integrations/hermes/lib/", "integrations/kimi/lib/")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
EMAIL_OK = re.compile(r"@([a-z0-9-]+\.)*(example\.(com|org|net)|users\.noreply\.github\.com|localhost)$|^noreply@|^git@github\.com$", re.I)
IPV4 = re.compile(r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d.])")
# 시험·문서용으로 허락된 주소 범위
IP_OK = [ipaddress.ip_network(n) for n in (
    "127.0.0.0/8", "0.0.0.0/8", "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "100.64.0.0/24",
    "10.0.0.0/24", "192.168.0.0/24", "172.16.0.0/24", "172.17.0.0/16", "172.18.0.0/24", "169.254.169.254/32",
    "255.255.255.255/32", "224.0.0.0/8", "8.8.8.8/32", "1.1.1.1/32",
)]
SECRET = re.compile(
    r"(sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|xox[abp]-[A-Za-z0-9-]{20,}"
    r"|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|ops_[A-Za-z0-9]{40,}|pa-[A-Za-z0-9_-]{30,}|AIza[0-9A-Za-z_-]{35}"
    r"|GOCSPX-[A-Za-z0-9_-]{20,}|eyJhbGciOi[A-Za-z0-9_-]{30,}\.[A-Za-z0-9_-]{20,})"
)
PRIVATE_WORDS = re.compile(r"tail[0-9a-f]{6}\.ts\.net|/Users/(?!example/|runner/|Shared/)[A-Za-z][A-Za-z0-9_-]+/|/home/(?!ubuntu/|runner/|example/)[a-z][a-z0-9_-]+/")


def files(argv: list[str]) -> list[str]:
    if argv:
        return argv
    return subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.splitlines()


def ip_bad(m: re.Match) -> bool:
    try:
        ip = ipaddress.ip_address(".".join(m.groups()))
    except ValueError:
        return False
    if any(int(g) > 255 for g in m.groups()):
        return False
    return not any(ip in n for n in IP_OK)


def main(argv: list[str]) -> int:
    problems = []
    for name in files(argv):
        p = Path(name)
        if p.suffix in SKIP_SUFFIX or p.name in SKIP_NAMES or name.startswith(SKIP_DIRS) or not p.is_file():
            continue
        try:
            text = p.read_text("utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for no, line in enumerate(text.splitlines(), 1):
            if "allow-public" in line:
                continue
            for m in EMAIL.finditer(line):
                if not EMAIL_OK.search(m.group(0)) and not m.group(0).startswith(("@", "noreply")):
                    problems.append(f"{name}:{no}: email-like text")
            for m in IPV4.finditer(line):
                if ip_bad(m):
                    problems.append(f"{name}:{no}: IP address {'.'.join(m.groups()[:2])}.x.x")
            if SECRET.search(line):
                problems.append(f"{name}:{no}: secret-like value")
            if PRIVATE_WORDS.search(line):
                problems.append(f"{name}:{no}: private host/path")
    for p in problems:
        print(p)
    if problems:
        print(f"check_public: {len(problems)} problem(s). Remove them or mark a truly public line with 'allow-public'.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
