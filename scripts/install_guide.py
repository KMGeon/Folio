#!/usr/bin/env python3
"""docs/guide/agent-install.md 의 명령 상자를 적힌 순서대로 진짜로 돌린다. 안내문이 곧 시험이라 둘이 어긋날 수 없다.

    MEMORY_FAKE_MODELS=1 python3 scripts/install_guide.py                       # 나온 릴리스로
    MEMORY_FAKE_MODELS=1 python3 scripts/install_guide.py --bundle folio.tar.gz # 이 저장소의 묶음으로

Folio 가 없는 새 컴퓨터에서만 돈다 (CI 의 맥·리눅스·윈도우 WSL). Docker 와 claude·codex 명령이 있어야 한다.
사용자가 브라우저에서 할 일(계정, 토큰 복사)은 같은 주소를 불러 대신하고, AI 는 가짜 모델이라 키가 없다.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "guide" / "agent-install.md"
BUNDLE = "curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz"
URL = "http://localhost:8080"
# 단계 → 그 단계의 상자마다 나와야 하는 글. 상자 수가 달라지면 여기도 고쳐야 한다
EXPECT: dict[int, list[list[str]]] = {
    1: [["docker 켜짐", "정상", "8080 비어 있음"]],
    2: [["이 떴습니다", "설치 코드"]],
    3: [[], ["정리용 AI True 검색용 AI True"]],
    4: [["folio-memory"], ["folio-memory"], ["저장함"]],
    5: [["정상=True", "우편함 정상", "에이전트 이름은 laptop"]],
}
# 클립보드 명령 (담기, 꺼내기). 안내문의 '클립보드 명령' 표와 같아야 한다. mac 은 상자에 적힌 그대로 쓴다
CLIPBOARD = {
    "file": ('cat > "$GUIDE_CLIP"', 'cat "$GUIDE_CLIP"'),
    "wsl": ("clip.exe", "powershell.exe -NoProfile -Command Get-Clipboard"),
    "mac": None,
}


def boxes(text: str) -> dict[int, list[str]]:
    """단계 번호 → 그 단계의 bash 상자들."""
    steps = {}
    for m in re.finditer(r"^## (\d)단계\..*?$(.*?)(?=^## )", text, re.M | re.S):
        steps[int(m[1])] = re.findall(r"^```bash\n(.*?)^```", m[2], re.M | re.S)
    return steps


def shims(folder: Path, clipboard: str) -> None:
    """상자에 적힌 이름을 이 컴퓨터의 명령으로 잇는다. 브라우저는 열지 않는다."""
    commands = {"open": 'echo "브라우저: $*"'}
    if pair := CLIPBOARD[clipboard]:
        commands |= {"pbcopy": pair[0], "pbpaste": pair[1]}
    for name, body in commands.items():
        path = folder / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)
    if sys.platform == "darwin":  # 맥에 원래 있는 bash 3.2 로도 setup.sh 가 돌아야 한다
        (folder / "bash").symlink_to("/bin/bash")


def shell(script: str, env: dict[str, str]) -> str:
    print("\n$ " + script.strip().replace("\n", "\n  "), flush=True)
    r = subprocess.run(["bash", "-c", script], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1500)
    print(r.stdout, flush=True)
    return r.stdout


def user_in_browser(env: dict[str, str]) -> None:
    """3단계에서 사용자가 하는 일: 복사된 설치 코드로 계정을 만들고, 토큰을 만들어 복사한다."""
    web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(path: str, body: dict) -> bytes:
        headers = {"Content-Type": "application/json", "Origin": URL}
        with web.open(urllib.request.Request(URL + path, json.dumps(body).encode(), headers), timeout=60) as r:
            return r.read()

    web.open(URL + "/login", timeout=60).close()
    code = subprocess.run(["bash", "-c", "pbpaste"], env=env, capture_output=True, text=True, check=True).stdout.strip()
    call("/api/auth/setup", {"handle": "guide", "password": "guide-only-password", "code": code})
    token = json.loads(call("/api/tokens", {"name": "guide"}))["token"]
    subprocess.run(["bash", "-c", "pbcopy"], env=env, input=token, text=True, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", type=Path, help="릴리스 대신 쓸 설치 묶음")
    ap.add_argument("--clipboard", choices=CLIPBOARD, default="file")
    a = ap.parse_args()
    if os.environ.get("MEMORY_FAKE_MODELS") != "1":
        sys.exit("MEMORY_FAKE_MODELS=1 로 돌립니다 (AI 키를 쓰지 않습니다)")
    for used in ("~/folio", "~/.config/folio-memory/config.json"):
        if Path(used).expanduser().exists():
            sys.exit(f"새 컴퓨터에서만 돌립니다: {used} 가 이미 있습니다")

    steps = boxes(GUIDE.read_text(encoding="utf-8"))
    counts = {n: len(b) for n, b in steps.items() if b}
    if counts != {n: len(e) for n, e in EXPECT.items()}:
        sys.exit(f"안내문의 상자 수가 이 시험과 다릅니다: {counts}")

    with tempfile.TemporaryDirectory() as tmp:
        shims(Path(tmp), a.clipboard)
        env = {**os.environ, "PATH": f"{tmp}{os.pathsep}{os.environ['PATH']}", "GUIDE_CLIP": f"{tmp}/clip"}
        for number, expected in EXPECT.items():
            for i, wanted in enumerate(expected):
                box = steps[number][i]
                if a.bundle and BUNDLE in box:
                    box = box.replace(BUNDLE, f"cat {a.bundle.resolve()}")
                out = shell(box, env)
                if missing := [w for w in wanted if w not in out]:
                    sys.exit(f"{number}단계 {i + 1}번째 상자: 나와야 할 글이 없습니다: {missing}")
                if number == 3 and i == 0:
                    user_in_browser(env)
        left = subprocess.run(["bash", "-c", "pbpaste"], env=env, capture_output=True, text=True).stdout.strip()
        if left:
            sys.exit("로그인한 뒤에도 클립보드에 토큰이 남아 있습니다")
    print(f"\n안내문 통과: {sys.platform} {os.uname().machine} · python {sys.version.split()[0]} · {shutil.which('claude')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
