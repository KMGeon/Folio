#!/usr/bin/env bash
# 떠 있는 Folio 를 처음 쓰는 사람처럼 써 본다: 관리자 만들기 → 토큰 만들기 → 기억 넣고 찾기. CI 와 릴리스 워크플로가 쓴다.
#   scripts/smoke.sh <setup.sh 를 돌린 폴더> [기대하는 버전]
# 가짜 모델(MEMORY_FAKE_MODELS=1)로 띄운 새 서버에만 쓴다. 계정과 기억을 만든다.
set -euo pipefail
cd "${1:?folder}"
url=$(sed -n 's/^FOLIO_PUBLIC_URL=//p' .env)
FOLIO_SETUP_CODE=$(sed -n 's/^FOLIO_SETUP_CODE=//p' .env) python3 - "$url" "${2:-}" <<'PY'
import http.cookiejar, json, os, secrets, sys, time, urllib.request

base, want = sys.argv[1], sys.argv[2]
web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(path, body=None, token=None):
    headers = {"Content-Type": "application/json", "Origin": base}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    with web.open(urllib.request.Request(base + path, data, headers), timeout=30) as r:
        return r.read()


health = json.loads(call("/api/health"))
assert health["status"] == "ok" and (not want or health["version"] == want), health
assert b"<html" in call("/login")
me = {"handle": "smoke", "password": "smoke-only-password"}
if json.loads(call("/api/auth/methods"))["setup_required"]:
    call("/api/auth/setup", {**me, "code": os.environ["FOLIO_SETUP_CODE"]})
    first = True
else:  # 업데이트한 서버: 앞선 시험이 남긴 계정과 기억이 그대로 있어야 한다
    call("/api/auth/password/login", me)
    first = False
token = json.loads(call("/api/tokens", {"name": f"smoke-{secrets.token_hex(4)}", "agent": "smoke"}))["token"]
note = "릴리스 확인용 기억: 파란 고래는 바다에 산다"
if first:
    call("/memory/api/memory/episodes", {"kind": "note", "body": note, "profile": "smoke", "idempotency_key": "smoke-1"}, token)
for _ in range(30):  # 색인은 작업자가 뒤에서 한다
    found = json.loads(call("/memory/api/memory/recall", {"query": "파란 고래", "profile": "smoke"}, token))["results"]
    if any("파란 고래" in json.dumps(r, ensure_ascii=False) for r in found):
        break
    time.sleep(2)
else:
    sys.exit(f"smoke: 넣은 기억을 찾지 못했습니다: {found}")
print(f"smoke ok: {base} {health['version']}")
PY
