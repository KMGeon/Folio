# Folio 설계서

> 상태: 초안 (2026-12-21). 브레인스토밍에서 정한 것을 한 장에 모았다.
> 이 저장소는 **공개**다. IP·이메일·비밀값은 어떤 파일에도, 커밋 작성자에도 넣지 않는다.

## 0. 한 줄 요약

옛 `folio-ai`(server · web, Supabase 사용)와 `folio-memory`(기억 엔진)를 이 저장소 하나로 모은다.
Supabase는 걷어내고 PostgreSQL 한 대로 옮기며, 비밀값은 전부 1Password로 관리한다.

## 1. 전체 구조

```
                인터넷
                  │ 443
              ┌───▼───┐
              │ Caddy │  TLS
              └─┬───┬─┘
  /api, /mcp    │   │  나머지
           ┌────▼─┐ ┌▼────┐
           │server│ │ web │  Next.js (화면만, DB에 직접 붙지 않음)
           └──┬───┘ └─────┘
              │ 내부망만 (바깥 포트 없음)
           ┌──▼─────┐
           │ memory │  server + worker (받기 · 추출 · 검색 · 드림)
           └──┬─────┘
     ┌────────▼───────────────┐
     │ PostgreSQL 1대 "folio"  │
     │  schema app    ← server │
     │  schema memory ← memory │
     └────────────────────────┘
```

## 2. 저장소 배치

```
Folio/
├── server/            패키지 folio-server (옛 folio-ai api) — 바깥 문
│   ├── pyproject.toml · uv.lock · Dockerfile · AGENTS.md
│   ├── src/folio_server/
│   └── tests/
├── memory/            패키지 folio-memory-server — 내부 엔진
│   ├── pyproject.toml · uv.lock · Dockerfile · AGENTS.md
│   ├── src/folio_memory_server/
│   ├── sdk/           패키지 folio-memory (memory를 부르는 클라이언트 = memory의 약속)
│   └── tests/
├── web/               Next.js
├── plugins/           claude-code · antigravity (lib/ = memory/sdk 복사본, sync.py로 맞춤)
├── env/               local.env.op · test.env · prod.env.op (참조만, 값 없음)
├── deploy/            compose · Caddy · 무중단 전환 스크립트
├── .claude/skills/pr-craft/
├── ruff.toml          검사 규칙 한 벌
└── Makefile
```

### 2.1 완전 분리 규칙

| 항목 | 규칙 | 무엇으로 막나 |
|---|---|---|
| 설치·잠금 파일 | 폴더마다 따로 (`pyproject.toml` + `uv.lock`) | — |
| 서로의 코드 | server는 memory 코드를 import하지 않는다. `memory/sdk`만 쓴다 | import-linter (CI) |
| DB | 같은 PostgreSQL, 스키마·DB 계정은 따로. 두 스키마 사이 외래 키 없음. 잇는 값은 문자열 `account` 하나 | `GRANT` |
| 공통 코드 | 두지 않는다. 겹치는 작은 코드(설정 읽기·로그)는 각자 둔다 | — |
| 테스트·배포 | `server/**`가 바뀌면 server만, `memory/**`가 바뀌면 memory만 | CI 경로 필터 |
| 약속 | memory의 OpenAPI 문서가 계약. 바꾸면 SDK 버전을 올린다 | — |

의존 방향:

```
web ──HTTP──▶ server ──memory/sdk(HTTP)──▶ memory
plugins ──────memory/sdk──────▶ server (/memory/*)
```

server는 `/memory/*`를 memory와 **같은 모양 그대로** 넘긴다. 그래서 SDK 하나가 주소만 바꿔 쓰인다.

### 2.2 앱 안의 모양 (server · memory 공통)

```
src/folio_xxx/
├── main.py       앱 조립
├── config.py     환경 변수 (pydantic-settings)
├── db/           엔진 · 세션 · Alembic (자기 스키마만)
├── shared/       이 앱 안에서만 쓰는 공통 코드
└── <기능>/
    ├── router.py   HTTP 입구
    ├── service.py  일의 규칙
    ├── repo.py     SQL (이 기능의 테이블만)
    └── schemas.py  요청·응답 모양
```

층 규칙: `router → service → repo → db`. 다른 기능은 그 기능의 `service`만 부른다.

### 2.3 server 기능

| 폴더 | 하는 일 | 옛 folio-ai `api/folio_api/` |
|---|---|---|
| `auth/` | Google 로그인 · 쿠키 세션 · API 토큰 · 권한 | `session_auth` `token_auth` `tokens` `rbac` `principal` `scope` `confirm` `routes/tokens` `routes/me` |
| `accounts/` | 계정 | `routes/accounts` |
| `memory_gateway/` | `/memory/*` → memory (드림·페이지·검색 포함) | `proxy` `routes/mem0` `routes/summary` |
| `inbox/` | 에이전트 우편함 | `inbox` `inbox_store` `routes/inbox` |
| `jobs/` | 예약 작업 · 감시 · 알림 | `jobs` `job_*` `scheduler` `slot` `watch` `alerts` `routes/jobs` |
| `library/` | 서재 (손으로 쓰는 지침·스킬 문서) | `routes/library` |
| `usage/` | 사용량 (memory `metering`을 gateway로 읽음) | `usage` `routes/usage` |
| `mcp/` | MCP 입구 | `routes/mcp` `routes/mcp_connector` |

옛 `dream*` · `session_files` · `routes/sessions` · `routes/dream`은 가져오지 않는다 (3장).

### 2.4 memory 기능

| 폴더 | 하는 일 | 옛 folio-memory `server/src/folio_memory_server/` |
|---|---|---|
| `ingest/` | 세션·원문 받기 (덧붙이기만) | `routes/sessions` `storage/episodes` `storage/chunks` `pipeline/importer` |
| `extract/` | 원문에서 기억 뽑기 | `pipeline/extract` |
| `search/` | 벡터 + 키워드 + 재정렬 | `retrieval/search` `routes/memory` `storage/reindex` |
| `pages/` | 주제 페이지 · 드림 · 승인 카드 | `routes/pages` `pipeline/dream` `pipeline/cards` `domain/profile` |
| `privacy/` | 가리기 · 지우기 (purge 유일 경로) | `pipeline/redact` |
| `worker/` | 작업 큐 | `worker/runner` `storage/jobs` |
| `admin/` | 관리 · 점검 · 과금 기록 · 서비스 키 확인 | `routes/admin` `maintenance/doctor` `storage/metering` `domain/auth` |
| `providers/` | Voyage · Anthropic · 가짜 | `providers/*` |

## 3. 드림

| 항목 | 결정 |
|---|---|
| 드림 | **memory 드림 하나만.** 새 노트 → 주제 페이지 최신화. 옛 내용은 지우지 않고 `page_history`에 버전으로 남김 |
| 카드 | memory 드림의 카드(`brief_edit` · `page_split` · `page_merge` · `page_edit` · `promote_shared`)는 드림 직후 승인 없이 반영한다 (2026-12-21, mem0 Dream 방식). 고정(pinned) 페이지는 건드리지 않는다 |
| 하네스 카드 (지침·스킬·에이전트·훅 제안) | **뺀다.** 나중에 넣으면 memory 드림의 카드 종류로 붙인다 |

## 4. 인증

| 누가 | 무엇으로 | 어디서 확인 |
|---|---|---|
| 사람 | **Google 로그인만** → 쿠키 `folio_session` (httpOnly · Secure · SameSite=Lax) | server `auth/` |
| 에이전트 · 플러그인 · MCP | `Authorization: Bearer` API 토큰 (해시 저장, 프로필 선택 잠금) | server `auth/` |
| server → memory | `X-Service-Key` + `X-Folio-Account` / `X-Folio-Profile` | memory `admin/` |

- 로그인 허용 이메일 목록은 1Password에만 둔다.
- 계정은 Google 고유번호(`sub`)로 잇는다.
- memory는 서비스 키가 맞을 때만 계정·프로필 머리글을 믿는다. 바깥에서는 memory에 닿을 수 없다.

## 5. 기술 스택

| 칸 | 통일안 |
|---|---|
| Python | 3.12 · uv · FastAPI · uvicorn |
| DB 접근 | SQLAlchemy 2 + psycopg 3 + Alembic |
| 설정 | pydantic-settings |
| 바깥 호출 | httpx |
| 검사 | ruff · pyright · pytest (`ruff.toml` 한 벌) |
| 화면 | Next.js 16 · React 19 · TanStack Query · Tailwind 4 · vitest · pnpm. API 타입은 server OpenAPI에서 자동 생성 |
| DB 엔진 | PostgreSQL 17 + pgvector 0.8.7 + pg_bigm |
| 배포 | docker compose · Caddy · Blue-Green 전환 (옛 folio-ai 방식) |
| 빼는 것 | `@supabase/*`, `pyjwt`(Supabase 토큰), 옛 드림용 `anthropic` · `zstandard` (server에서) |

## 6. DB

```
database "folio"
├── schema app      DB 계정 folio_server
│   accounts · roles · api_tokens · login_sessions · inbox_* · jobs_* · library_* · alembic_version
└── schema memory   DB 계정 folio_memory
    episodes · chunks · episode_marks · pages · page_history · briefs · cards · runs · jobs · metering · alembic_version
```

## 7. 옛 데이터 이전 (전부 옮김)

| 옛 위치 | 새 위치 | 메모 |
|---|---|---|
| Supabase `auth.users` + Google 연결 | `app.accounts` (`sub` 저장) | 같은 Google 계정이면 같은 계정 |
| 토큰 · 권한 · 우편함 · 작업 · 서재 | `app.*` | 토큰은 해시째로 옮겨 재발급 없음 (해시 방식 확인 필요) |
| `session_chunks` · `dream_runs` · `dream_cards` | 옮기지 않음 | 내보낸 파일로만 보관 (저장소 밖) |
| mem0 기억 | `memory.*` | memory `importer` |

## 8. 비밀값 · 실행 환경 (1Password)

| 금고 | 항목 | 읽는 쪽 |
|---|---|---|
| `ai` 금고의 항목 `folio-prod` (지금) → 전용 금고 `folio-prod` (옮길 예정) | 운영 값 전부 (DB · memory · server · 배포 키 · 허용 이메일) | 개발자 + 배포용 서비스 계정 (읽기만) |

목표는 개인 항목이 섞이지 않은 전용 금고다. 금고 만들기는 사람 계정 권한이 필요해서, 그전까지는 `ai` 금고 안의 항목 하나로 운영한다.

| 환경 | 파일 | 실행 | 비밀값 |
|---|---|---|---|
| local | `env/local.env.op` | `op run --env-file=env/local.env.op -- ...` | 1Password 앱이 채움 |
| test | `env/test.env` | `make test` (CI도 같음) | **없음** (가짜 AI, 임시 DB 비밀번호) |
| prod | `env/prod.env.op` | GitHub Actions 배포 작업만 | 서비스 계정이 채움 |

GitHub Actions:

```
PR · push ──▶ test (경로별)            비밀값 0개 — 남이 보낸 PR도 안전
main push ──▶ deploy  (GitHub Environment "production", main만)
               ├─ OP_SERVICE_ACCOUNT_TOKEN 하나
               ├─ env/prod.env.op 로 deploy.env 채우기
               └─ git archive + deploy.env → ssh → 서버 .env(600) → compose up → 확인 → 전환
```

## 9. 배포 (바뀐 것만)

| 항목 | 설계 |
|---|---|
| 바뀐 것만 | 경로로 server · memory · web · db 를 고름. 문서만 바뀌면 배포 안 함 |
| 빌드 | GitHub ARM 러너(`ubuntu-24.04-arm`)에서 오라클과 같은 arm64 로. 서버 CPU 는 빌드에 안 씀 |
| 전달 | 레지스트리 없이 이미지를 SSH 로 직접 전달 (서버에 레지스트리 토큰 없음) |
| 전환 | server · web 은 서비스마다 blue/green, HAProxy 표 한 줄씩. memory 는 마이그레이션 → 교체, 작업자는 하던 일 끝내고 내려감 |
| 되돌리기 | 직전 칸이 살아 있으므로 표 한 줄만 되돌림 |

자세한 것은 `deploy/README.md`.

## 10. 작업 규칙

### 9.1 PR (`.claude/skills/pr-craft`)

| 항목 | 규칙 |
|---|---|
| 브랜치 | `main`에 직접 커밋하지 않음. 영어 소문자 2~4단어 |
| 커밋 | 이유 하나에 커밋 하나. 의존성 · refactor · feat/fix · 검증 중 고친 것을 나눔. 커밋마다 빌드·시험 통과 |
| 커밋 제목 | `feat: 한국어 요약`. 본문은 "왜"를 1~3줄 |
| PR 본문 | ELI5 → Summary + diff 표 → 테스트 및 검증 → 상세 변경 → 리뷰 → References |
| 숫자 | 지금 HEAD에서 실제로 돌린 결과만. 못 한 것은 "미검증"과 이유 |
| 병합 | merge commit (`gh pr merge --merge`). 사람이 요청할 때만 |

### 9.2 새지 않게 막는 장치

| 시점 | 검사 |
|---|---|
| 커밋 | ruff · pyright (바뀐 폴더) · 플러그인 lib 동기화 · 비밀값 · IP · 이메일 패턴 · `*.env.op`에 실제 값 금지 |
| push | 바뀐 폴더의 lint · typecheck · test |
| CI | 위 전체 + 커밋 작성자 이메일이 GitHub 가림 주소인지 |
| git 설정 | `user.email`은 GitHub 가림 주소(`…@users.noreply.github.com`) |
| `.gitignore` | `.env`, `*.env` (`*.env.op` · `test.env`는 허용) |

## 11. 아직 정하지 않은 것

| # | 쟁점 | 추천 |
|---|---|---|
| 1 | Google 로그인 라이브러리 | 구현 때 공식 문서로 고름 (Authlib 후보) |
| 2 | 옛 토큰 해시 방식이 새 방식과 같은지 | 이전 스크립트 쓸 때 확인 |
| 3 | 1Password에서 `env/prod.env.op` 파일 하나로 배포 .env를 채우는 방법 | 구현 때 공식 문서로 확인 |
| 4 | 우편함 Tailscale 신호 주소(토큰 없이 안 읽은 개수만)를 유지할지 | 유지, 단 주소 대역은 1Password에 |
