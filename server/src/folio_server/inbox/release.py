"""우편함 버전 동기화: 에이전트들이 맞춰야 할 판.

웹의 [모두 업데이트]는 편지를 보내지 않고 계정의 "원하는 판" 한 줄만 바꾼다 (웹은 읽기만, 2026-12-21 결정).
맥 플러그인은 세션 시작·지켜보기 중에 `GET /mcp/inbox/release`로 읽고 스스로 업데이트한 뒤 `PUT /mcp/inbox/me`로 보고한다.
"""

# 이 server 가 아는 최신 folio-memory 플러그인 판. integrations/sync.py --check 가 plugin.json 과 같은지 본다.
PLUGIN_VERSION = "0.12.0"
# 판 모양: 숫자 세 마디만. 에이전트가 이 문자열을 명령에 쓰지 않지만, 이상한 값은 처음부터 받지 않는다.
VERSION_PATTERN = r"^\d{1,4}\.\d{1,4}\.\d{1,4}$"
