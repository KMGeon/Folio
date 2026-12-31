# 공개 저장소와 보안 경계

Folio는 누구나 내려받아 자기 서버에 띄우는 공개 저장소다. 개인 흔적 유출과 인증 경계 우회를 막는 규칙을 모은다.

## 1. 공개 저장소 유출 금지 (`scripts/check_public.py`)

어떤 파일(코드, 테스트, 문서, 주석, 스크린샷)에도, 커밋 작성자 정보에도 아래 값을 넣지 않는다.

| 금지 항목 | 대신 쓸 예시 값 |
|---|---|
| 실제 이메일 | `user@example.com`, 커밋 이메일은 `…@users.noreply.github.com` |
| 실제 IP·개인 Tailscale 주소(`tail*.ts.net`) | `192.0.2.x`, `100.64.0.x`, `127.0.0.1` |
| 실제 도메인·호스트 이름 | `folio.example.com` |
| 개인 홈 경로 (`/Users/<실제이름>/`, `/home/<실제이름>/`) | `/Users/example/`, `/home/example/` |
| 실제 API 키·토큰·JWT·개인키 | 가짜 조합 (`memory/sdk/tests/fake_secrets.py` 참고) |
| 특정 주인 이름·시간대·언어 하드코딩 | 환경 변수(`FOLIO_OWNER_NAME`, `FOLIO_HUMAN_DESK`, `FOLIO_TIMEZONE`, `MEMORY_TIMEZONE`, `MEMORY_LANGUAGE`)와 브라우저 `window.location.origin` |

- `scripts/check_public.py`가 커밋 훅과 CI에서, `gitleaks`가 CI에서 전체 Git 이력을 검사한다.
- 정말 공개해도 되는 줄만 줄 끝에 `allow-public`을 붙인다. 비밀값·개인정보에는 절대 쓰지 않는다.

## 2. 인증·권한 경계 (`docs/CONTRACTS.md` §2·§4·§5)

| 경계 | 지켜야 할 규칙 | 위치 |
|---|---|---|
| 바깥 → `/memory/*` | 호출자가 보낸 `X-Folio-*`, `Authorization`, `X-API-Key`, `Cookie` 헤더를 **전부 제거**한 뒤, `server`가 검증한 `Principal`로 새 `X-Folio-*` 헤더를 붙여 보낸다 | `server/src/folio_server/memory_gateway/` |
| 요청의 에이전트 이름 | 토큰은 인증만 한다. 호출자가 밝힌 `X-Agent-Id`는 `server`가 토큰의 고정된 이름, 에이전트 표(`app.agents`)와 맞춰 본 뒤 `Principal.agent`로 정한다. `memory`로는 정한 이름만 `X-Folio-Agent`로 보낸다 | `server/src/folio_server/auth/` |
| `server` → `memory` | `X-Folio-Service-Key`가 `MEMORY_SERVICE_KEY`와 상수 시간 비교로 일치할 때만 `X-Folio-*` 헤더를 신뢰한다. 키 없이 온 `X-Folio-*`는 무시. `memory`는 바깥 포트를 열지 않는다 | `memory/src/folio_memory_server/shared/auth.py` |
| AI 설정 경로 (`/api/memory/ai*`) | **관리자가 로그인한 브라우저 세션**에만 연다. 관리자 계정의 에이전트 API 토큰도 403으로 막는다 | `server/src/folio_server/memory_gateway/` |
| 브라우저 쿠키 상태 변경 | 쿠키(`folio_session`) 인증으로 오는 `POST`/`PUT`/`PATCH`/`DELETE`는 `Origin` 헤더가 `FOLIO_PUBLIC_URL`과 일치해야 한다 | `server/src/folio_server/auth/deps.py` |
| 토큰·비밀번호·AI 키 저장 | API 토큰·세션 쿠키는 sha256 해시만 저장(원문은 발급 시 1회 표시). 비밀번호는 Argon2id(12자 이상). DB에 저장하는 AI 키는 `MEMORY_SECRET_KEY`(32자 이상)로 암호화 | `server/src/folio_server/auth/`, `memory/src/folio_memory_server/ai/crypto.py` |
| 공개 웹 경로 | `/`, `/login`, `/docs`, `/use-cases`, `/pricing`, `/status`는 로그인 없이 열리므로 서버 사용자 데이터를 싣지 않는다 | `web/src/lib/auth-routes.ts` |

## 3. 비밀값과 실행 환경

- 빌드 시점(`docker build`, `pnpm build`)에 비밀값이나 서버별 주소를 넣지 않는다. 하나의 이미지가 환경 변수만으로 어디서나 동작해야 한다.
- 시험과 CI는 비밀값 없이 가짜 모델과 임시 DB 비밀번호만으로 통과해야 한다(외부 기여자 PR 안전성 보장).
- 특정 외부 비밀값 관리 서비스에 의존하는 코드를 저장소에 넣지 않는다.
