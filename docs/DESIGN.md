# Folio 설계서

> 이 문서는 Folio가 왜 지금의 구조·드림·인증·릴리스 방식을 택했는지 정리한 설계 기준서다.
> 패키지별 소유권과 새 코드 작성 절차는 [`ARCHITECTURE.md`](ARCHITECTURE.md), 서비스 사이 API·머리글·스키마 약속은 [`CONTRACTS.md`](CONTRACTS.md), 작업 시점별 상세 규칙은 [`agents-md-refs/`](agents-md-refs/)에 둔다.
> 이 저장소는 **공개**다. IP·이메일·비밀값은 어떤 파일에도, 커밋 작성자에도 넣지 않는다.

## 1. 전체 구조

```
                인터넷
                  │ 443
              ┌───▼───┐
              │ Caddy │  TLS
              └─┬───┬─┘
  /api, /memory,│   │  나머지
  /mcp          │   │
           ┌────▼─┐ ┌▼────┐
           │server│ │ web │  Next.js (화면만, DB에 직접 붙지 않음)
           └──┬───┘ └─────┘
              │ 내부망만 (바깥 포트 없음)
           ┌──▼─────┐
           │ memory │  API + worker (받기 · 추출 · 검색 · 드림)
           └──┬─────┘
     ┌────────▼───────────────┐
     │ PostgreSQL 1대 "folio"  │
     │  schema app    ← server │
     │  schema memory ← memory │
     └────────────────────────┘
```

- 바깥 데이터베이스 서비스 없이 PostgreSQL 한 대로 셀프호스트한다.
- 설치별 비밀값은 설치한 컴퓨터의 `selfhost/.env` 한 곳에 두고, AI 회사 키는 웹 설정 화면에서 암호화해 DB에 저장한다.

## 2. 저장소 배치와 패키지 분리

```
Folio/
├── server/            패키지 folio-server — 바깥 문 (로그인·토큰·우편함·예약 작업·/memory/* 전달)
│   ├── pyproject.toml · uv.lock · Dockerfile · AGENTS.md
│   ├── src/folio_server/
│   └── tests/
├── memory/            패키지 folio-memory-server — 내부 기억 엔진 (API + worker)
│   ├── pyproject.toml · uv.lock · Dockerfile · AGENTS.md
│   ├── src/folio_memory_server/
│   ├── sdk/           패키지 folio-memory (표준 라이브러리 전용 클라이언트·CLI·훅·가리기)
│   └── tests/
├── web/               Next.js 화면 (공개 화면 + 로그인 관리 화면)
├── integrations/      claude-code · codex · antigravity · hermes · kimi (lib/ = memory/sdk 복사본, sync.py로 맞춤)
├── docs/              최상위 = 개발·AI 문서(ARCHITECTURE·CONTRACTS·DESIGN·agents-md-refs), guide/ = 공개 사용자 문서
├── selfhost/          설치 묶음: compose · Caddy · db/init.sh · setup.sh (릴리스마다 folio-selfhost.tar.gz)
├── bench/             LoCoMo 벤치마크 측정
├── scripts/           공개 검사 · 경계 검사 · 변경 검사 · OpenAPI 타입 · 문서 동기화 · 릴리스 · 스모크
├── .claude/skills/    pr-craft (커밋·PR) · f-review (병합 전 버그 리뷰)
├── ruff.toml          파이썬 검사 규칙 한 벌
└── Makefile
```

### 2.1 완전 분리 규칙

| 항목 | 규칙 | 무엇으로 막나 |
|---|---|---|
| 설치·잠금 파일 | 폴더마다 따로 (`pyproject.toml` + `uv.lock`, `web/pnpm-lock.yaml`) | — |
| 서로의 코드 | `server`와 `memory`는 서로 import하지 않는다. `memory/sdk`(`folio_memory`)만 공유한다 | `scripts/check_boundaries.py` (CI) |
| SDK 의존성 | `memory/sdk`는 파이썬 표준 라이브러리만 쓴다 (`integrations/*/lib/` 복사 호환) | `scripts/check_boundaries.py` (CI) |
| 내부 층 | `server`는 `router → service → repo → db`, `memory`는 `router → service·기능 모듈 → db`. router는 DB를 직접 조회하지 않고, 하위 층은 router를 import하지 않는다 | `scripts/check_boundaries.py` · `scripts/check_memory_structure.sh` (CI) |
| `memory` 기능 폴더 사이 | 폴더끼리도 파일끼리도 서로 물고 물리지 않는다. 여러 기능이 함께 쓰는 코드는 `shared/`에 둔다 | `scripts/check_memory_structure.sh` (CI) |
| DB | 같은 PostgreSQL, 스키마(`app`·`memory`)·DB 계정은 따로. 두 스키마 사이 외래 키·조인 없음. 잇는 값은 문자열 `account` 하나 | `selfhost/db/init.sh` `GRANT` |
| 공통 코드 | 별도 공용 백엔드 패키지를 두지 않는다. 겹치는 작은 코드(설정 읽기·로그)는 각자 둔다 | `scripts/check_boundaries.py` |
| 테스트·검사 | `server/**`가 바뀌면 server, `memory/**`가 바뀌면 memory만 선택 실행 | `make check-changed` · CI 경로 필터 |
| 계약 | `server`·`memory` OpenAPI 문서 → `web/src/lib/api/*.gen.ts`, `memory/sdk` → `integrations/*/lib/` | `make check-api-types` · `integrations/sync.py --check` |

의존 방향과 요청 흐름, 새 코드 작성 위치는 [`ARCHITECTURE.md`](ARCHITECTURE.md)에 있다.

### 2.2 `server` 기능 영역

| 폴더 | 하는 일 |
|---|---|
| `auth/` | Google 로그인(code+PKCE), 아이디·비밀번호 로그인(Argon2id + 시도 제한), 쿠키 세션, API 토큰, 권한, `/api/me`, `/api/tokens` |
| `accounts/` | 계정 목록, 추가, 비밀번호 재설정, 정지, 마스터 지정 |
| `memory_gateway/` | `/memory/{path}` → memory 1:1 전달, 외부 `X-Folio-*` 제거 및 검증된 서비스 헤더 부착, `/api/memory/ai*` 브라우저 관리자 전용 잠금 |
| `inbox/` | 에이전트 표와 우편함 (`/mcp/inbox*`, `/api/inbox/*`, 웹훅) |
| `jobs/` | 예약 작업 목록·감시·알림·장비 타이머 파일 생성 |
| `usage/` | 사용량과 에이전트마다의 쓰임 (`/api/usage*` → memory `/api/memory/usage*`, 편지와 마지막 접속을 더함) |
| `mcp/` | 클라우드 커넥터 MCP (`/mcp/connector`) |

표 `library_docs`, `mem0_events`, `mem0_compat_calls`는 없앤 기능의 것이다. 이미 돌고 있는 서버의 자료를 지키려고 남겼고 읽는 코드는 없다.

### 2.3 `memory` 기능 영역

| 폴더 | 하는 일 |
|---|---|
| `ingest/` | 세션 원문 줄·에피소드 받기(덧붙이기만), 색인 조각 |
| `extract/` | 세션 원문에서 기억 노트 추출. 대화 중에도 5번 주고받을 때마다 뽑는다 |
| `search/` | 벡터(HNSW) + 낱말(`pg_bigm`) + RRF + 재정렬, 재색인 |
| `pages/` | 주제 페이지·브리프·드림·승인 카드 |
| `ask/` | 기억에 물어보기: 한 문장 답과 근거, 추천 질문 |
| `standup/` | 하루 스탠드업 생성·조회·수정 |
| `worklog/` | 한 일: 세션 원문을 읽어 하루와 한 주에 한 일을 정리·조회 |
| `privacy/` | 가리기(`redact`) · 지우기(`purge`) 유일 경로 |
| `worker/` | `SKIP LOCKED`로 작업을 가져가는 임대·심장박동 작업자 |
| `admin/` | 점검(`doctor`), 상태·통계(`stats`), 사용량과 비용(`usage`) |
| `shared/` | 여러 기능이 함께 쓰는 것: 서비스 키·API 키 인증(`auth`), 프로필 결정(`profile`), 사용량 기록(`metering`), 작업 넣기(`queue`), 실행 묶음(`app` · `state`) |
| `ai/` | 웹에서 고르는 AI 회사·모델·암호화 키, 무중단 런타임 교체, 임베딩 색인 전환 |
| `mcp/` | 기억 MCP 입구 (`/mcp`) |
| `providers/` | OpenAI · Anthropic · Gemini · Voyage · 가짜 모델 및 기본 모델 묶음(`registry.py`) |

## 3. 드림

| 항목 | 결정 |
|---|---|
| 드림 | **memory 드림 하나만.** 새 노트 → 주제 페이지 최신화. 옛 내용은 지우지 않고 `memory_page_history`에 버전으로 남긴다 |
| 카드 반영 | 드림 카드(`page_split` · `page_merge` · `page_edit` · `promote_shared` · 에이전트 브리프)는 드림 직후 승인 없이 반영한다(`MEMORY_DREAM_AUTO_APPLY`). 공용 브리프(`shared`, 나 프로필)는 승인 카드 없이 드림이 고친다. 사람이 써 둔 것은 `profile-seed --apply` 전까지 그대로 둔다 |
| 보호 규칙 | 고정(`pinned`) 페이지는 드림이 수정하지 않는다. 주인 본인 페이지(`entity/me`)는 `personal` 프로필에만 두며 공용 승격을 막는다 |

상세 드림 규칙은 [`memory/docs/dream-rules.md`](../memory/docs/dream-rules.md)에 있다.

## 4. 인증

| 누가 | 무엇으로 | 어디서 확인 |
|---|---|---|
| 사람 | Google 로그인(Google 키 설정 시) 또는 아이디·비밀번호 → 쿠키 `folio_session` (`HttpOnly; SameSite=Lax`, https면 `Secure`) | `server/src/folio_server/auth/` |
| 에이전트 · 플러그인 · MCP | `Authorization: Bearer` 또는 `X-API-Key` API 토큰 (sha256 해시 저장, 선택적 프로필 잠금). 어느 에이전트인지는 `X-Agent-Id`로 밝힌다 | `server/src/folio_server/auth/` |
| `server` → `memory` | `X-Folio-Service-Key` + `X-Folio-Account` / `X-Folio-Profile-Lock` / `X-Folio-Agent` 등 | `memory/src/folio_memory_server/shared/` |

- Google 로그인 허용 이메일은 `.env`의 `FOLIO_ALLOWED_EMAILS`에 두고, 계정은 Google 고유번호(`sub`)로 잇는다.
- `memory`는 서비스 키가 상수 시간 비교로 맞을 때만 `X-Folio-*` 헤더를 믿으며, 바깥 포트를 열지 않는다.

### 4.1 토큰과 에이전트

**토큰은 인증만 한다. 에이전트는 요청이 밝히는 이름이고, server의 에이전트 표(`app.agents`)가 기준이다.**

```mermaid
flowchart LR
  T[토큰<br/>어느 계정인가 · 무엇을 할 수 있나] --> S{server}
  A[X-Agent-Id<br/>누가 하는 일인가] --> S
  S <--> R[(app.agents<br/>이름 · 도구 · 마지막 접속 · 꺼짐)]
  S --> I[우편함 주소]
  S --> B[브리프 칸]
  S --> M[기억의 꼬리표]
```

| | 토큰 | 에이전트 |
|---|---|---|
| 무엇 | 비밀값 | 이름. 비밀이 아니다 |
| 가지는 것 | 권한, 프로필 잠금, 공용 읽기, 브리프 받기 | 우편함, 브리프 칸, 기억의 꼬리표 |
| 몇 개 | 하나를 여러 에이전트가 함께 쓸 수 있다 | 일하는 프로그램이나 기기마다 하나 |
| 없애기 | 폐기 | 끄기. 표의 줄과 편지, 기억은 남는다 |

- **까닭**: 에이전트를 늘릴 때마다 비밀값을 만들고 옮기지 않게 한다. 우편함, 브리프 칸, 기억이 표 하나의 같은 이름을 가리킨다.
- **등록 단계가 없다**: 처음 보는 이름을 밝히면 표에 올라간다.
- **고정은 선택 잠금이다**: 토큰에 이름을 고정하면 그 이름으로만 쓸 수 있다. 요청이 이름표를 보내고 토큰의 값이 그것을 잠그는 방식은 프로필과 같다.
- **계정이 보안 경계다**: 고정하지 않은 토큰은 그 계정의 어떤 이름이든 밝힐 수 있다. 에이전트 이름은 같은 계정 안의 일을 나누는 표시이지 서로를 막는 벽이 아니다.
- **이름은 바꾸지 않는다**: 편지, 브리프 칸, 기억이 그 글자를 가리키기 때문이다.

정하는 규칙과 오류 번호는 [`CONTRACTS.md`](CONTRACTS.md) 4장에 있다.

## 5. 기술 스택

| 영역 | 선택 |
|---|---|
| Python 백엔드 (`server`, `memory`) | Python 3.12 · uv · FastAPI · uvicorn · SQLAlchemy 2 · psycopg 3 · Alembic · pydantic-settings · httpx |
| SDK (`memory/sdk`) | Python 3.10+ 표준 라이브러리 전용 (외부 의존성 0) |
| 백엔드 검사 | ruff (`ruff.toml` 한 벌) · pyright · pytest |
| 웹 (`web`) | Next.js 16 · React 19 · TanStack Query · Tailwind 4 · shadcn(관리 화면) · Astryx(공개 화면) · vitest · Playwright · pnpm |
| DB | PostgreSQL 17 + pgvector 0.8.7 + `pg_bigm` (`memory/docker/postgres`) |
| 배포 | GHCR 멀티아키텍처 이미지(amd64·arm64) + docker compose · Caddy (`selfhost/`) |

## 6. DB

```
database "folio"
├── schema app      DB 계정 folio_server
│   accounts · api_tokens · agents · login_sessions · login_states · login_attempts · inbox_* · job_runs · job_states · job_hosts ·
│   library_docs · mem0_events · mem0_compat_calls (셋은 안 씀) · alembic_version
└── schema memory   DB 계정 folio_memory
    memory_keys · memory_raw_lines · memory_session_extracts · memory_episodes · memory_chunks · memory_episode_marks ·
    memory_pages · memory_page_history · memory_briefs · memory_brief_agents ·
    memory_profile_lines · memory_profile_evidence · memory_cards ·
    memory_runs · memory_jobs · memory_workers · memory_usage · memory_standups ·
    memory_worklogs · memory_worklog_since · memory_ai_settings · memory_ai_keys · memory_ai_refusals · alembic_version
```

## 7. 비밀값 · 실행 환경

| 환경 | 비밀값 |
|---|---|
| 셀프호스트 설치 | `selfhost/setup.sh`가 무작위로 만들어 `selfhost/.env`(권한 600)에 둔다. AI 키는 설정 화면에서 넣고 `MEMORY_SECRET_KEY`로 암호화해 DB에 둔다 |
| 시험 · CI | **없음** (가짜 AI, 임시 DB 비밀번호) |
| 벤치마크 | `bench/.env` (git 제외) |

특정 외부 비밀값 관리 서비스에 기대지 않는다. 내려받아 바로 띄울 수 있어야 한다.

## 8. 릴리스

```
main 병합   ──▶ CI (바뀐 폴더 시험만, 배포 없음)
태그 v*     ──▶ 버전·변경 기록 확인 → 전체 시험 → amd64·arm64 이미지 → GHCR
                 → 올린 이미지로 실제 설치 스모크 시험 → latest 태그 · GitHub Release (설치 묶음 첨부)
```

| 항목 | 설계 |
|---|---|
| 버전 줄기 | 둘: 서버 묶음 `v*`(이미지 4개가 늘 같은 버전)와 플러그인 `plugin-v*` |
| 설치·업데이트 | 설치 묶음의 `VERSION`과 같은 이미지만 받는다. 업데이트 전에 DB를 백업한다 |
| 되돌리기 | 마이그레이션은 추가 전용(앞으로만)으로 쓴다. 옛 버전으로 가려면 업데이트 전 백업을 되살린다 |

절차는 [`CONTRIBUTING.md`](../CONTRIBUTING.md)에 있다.
