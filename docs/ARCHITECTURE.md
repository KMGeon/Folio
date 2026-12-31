# Folio 구조 지도

패키지마다 무엇을 맡고, 경계를 어떻게 나누며, 새 코드를 어디에 어떤 순서로 넣는지 적는 지도다.
설계의 배경과 결정은 [`DESIGN.md`](DESIGN.md), 서비스·폴더 사이의 API·머리글·스키마 약속은 [`CONTRACTS.md`](CONTRACTS.md)에 있다.

한 가지 핵심만 기억하면 된다. **Folio는 세 실행 서비스(`web` · `server` · `memory`)와 하나의 공유 클라이언트(`memory/sdk`)로 나뉜다.**
`server`와 `memory`는 서로의 코드를 가져오지 않고, 같은 PostgreSQL 안에서도 스키마(`app` · `memory`)와 DB 계정을 따로 쓴다.

---

## 1. 패키지 지도와 소유권

```mermaid
flowchart TB
  subgraph clients[에이전트 · 사람]
    browser[브라우저]
    plugins[에이전트 연동<br/>integrations/]
    cli[CLI · 파이썬 코드<br/>memory/sdk]
  end

  subgraph edge[바깥 문]
    caddy[Caddy TLS<br/>selfhost/]
    web[web/<br/>Next.js 화면]
    server[server/<br/>folio-server]
  end

  subgraph core[내부망 전용 · 바깥 포트 없음]
    memory[memory/<br/>folio-memory-server API + worker]
  end

  subgraph db[PostgreSQL 1대 "folio"]
    app[(schema app<br/>계정 folio_server)]
    mem[(schema memory<br/>계정 folio_memory)]
  end

  browser --> caddy
  caddy -- "/api, /memory, /mcp" --> server
  caddy -- "나머지 화면" --> web
  web -- "HTTP (/api, /memory)" --> server
  plugins -- "memory/sdk 복사본" --> server
  cli -- "memory/sdk (HTTP)" --> server
  server -- "X-Folio-Service-Key + X-Folio-*" --> memory
  server --> app
  memory --> mem
```

| 패키지 | 맡는 일 | 진입점 | 잠금·실행 | 고치기 전에 읽을 문서 |
|---|---|---|---|---|
| `server/` | 바깥 문: 로그인·쿠키 세션·API 토큰·권한, 계정, 에이전트 표와 우편함, 예약 작업, `/memory/*` 전달, 클라우드 MCP | `server/src/folio_server/main.py`, `cli.py` | `server/pyproject.toml` · `uv.lock` | [`server/AGENTS.md`](../server/AGENTS.md) |
| `memory/` | 기억 엔진: 원문 받기(덧붙이기만), 노트 추출, 벡터+낱말 검색·재정렬, 주제 페이지·드림·브리프, 가리기·지우기, 작업자 큐, AI 회사·키 관리 | `memory/src/folio_memory_server/main.py`, `worker/runner.py`, `cli.py` | `memory/pyproject.toml` · `uv.lock` | [`memory/AGENTS.md`](../memory/AGENTS.md), [`memory/docs/ARCHITECTURE.md`](../memory/docs/ARCHITECTURE.md) |
| `memory/sdk/` | `folio-memory` 파이썬 클라이언트·CLI·stdio MCP 다리·훅 공통 로직·비밀값 가리기. **표준 라이브러리만 사용** | `memory/sdk/src/folio_memory/__init__.py`, `cli.py`, `hooks.py` | `memory/sdk/pyproject.toml` (의존성 0) | [`memory/sdk/AGENTS.md`](../memory/sdk/AGENTS.md) |
| `web/` | 공개 화면(`/`, `/docs`, `/use-cases`, `/pricing`, `/status`)과 로그인한 관리 화면. DB 직접 연결 금지 | `web/src/app/`, `web/src/proxy.ts` | `web/package.json` · `pnpm-lock.yaml` | [`web/AGENTS.md`](../web/AGENTS.md), [`design-system.md`](design-system.md) |
| `integrations/` | 에이전트별 얇은 껍데기: Claude Code · Codex · Antigravity · Hermes · Kimi(나 프로필만) 플러그인(`lib/`는 `memory/sdk` 복사본), Hermes 우편함 MCP | `integrations/*/hooks/`, `integrations/hermes/folio_inbox_mcp.py` | `integrations/sync.py`로 동기화 | [`integrations/AGENTS.md`](../integrations/AGENTS.md) |
| `selfhost/` | 셀프호스트 배포 묶음: `compose.yaml`, Caddy, DB 초기화(`db/init.sh`), `setup.sh` | `selfhost/setup.sh`, `selfhost/compose.yaml` | 릴리스 때 `folio-selfhost.tar.gz` | [`selfhost/README.md`](../selfhost/README.md) |
| `bench/` | LoCoMo 정확도·토큰·지연 측정 및 차트 생성 | `bench/scripts/` | 별도 실행 (`bench/.env` git 제외) | [`bench/README.md`](../bench/README.md), [`bench/SETTINGS.md`](../bench/SETTINGS.md) |
| `scripts/` | 저장소 공통 검사·생성·릴리스: 공개 검사, 경계 검사, 변경 검사, OpenAPI 타입, 공개 문서 동기화, 버전·스모크 | `scripts/check_*.py`, `sync_site_docs.py`, `release.py` | 파이썬 표준 라이브러리 | [`CONTRIBUTING.md`](../CONTRIBUTING.md) |

### 토큰과 에이전트

토큰은 어느 계정인지와 무엇을 할 수 있는지만 정한다. 누가 하는 일인지는 요청이 `X-Agent-Id`로 밝히는 **에이전트 이름**이 정한다. 토큰 하나를 여러 에이전트가 함께 쓸 수 있다.

| 무엇 | 기준이 되는 곳 | 가리키는 것 |
|---|---|---|
| 토큰 | `app.api_tokens` | 계정, 권한, 프로필 잠금, (선택) 고정된 에이전트 이름 |
| 에이전트 | `app.agents` (계정 + 이름) | 우편함 주소, 브리프 칸(`memory_briefs`), 기억의 `agent` 꼬리표 |

`memory`에는 에이전트 표가 없다. `server`가 정해 `X-Folio-Agent`로 넘긴 이름을 그대로 쓴다. 정하는 규칙은 [`CONTRACTS.md`](CONTRACTS.md) 4장, 까닭은 [`DESIGN.md`](DESIGN.md) 4.1에 있다.

---

## 2. 패키지 분리 규칙과 강제 장치

자세한 경계 규칙과 예외는 [`agents-md-refs/package-boundaries.md`](agents-md-refs/package-boundaries.md)에 있다. 핵심만 모으면 아래와 같다.

| 경계 | 규칙 | 막는 장치 |
|---|---|---|
| `server/` ↔ `memory/` | 서로의 서버 패키지(`folio_server`, `folio_memory_server`)를 절대 import하지 않는다. 유일한 공유 코드는 `memory/sdk`(`folio_memory`)다 | `scripts/check_boundaries.py` (`make check-boundaries` · CI) |
| `memory/sdk/` | 파이썬 표준 라이브러리만 쓴다. 외부 패키지나 서버 패키지 import 금지 (`integrations/*/lib/`에 그대로 복사되기 때문) | `scripts/check_boundaries.py` + `memory/sdk/pyproject.toml` |
| `server/`·`memory/` 내부 층 | `server`는 `router → service → repo → db`, `memory`는 `router → service·기능 모듈 → db`. router는 DB를 직접 조회하지 않고, 하위 층은 router를 import하지 않는다. 다른 기능의 `router` 호출 금지 (예외: `memory`의 `mcp/router.py`, `server`의 `accounts/router.py` 비밀번호 헬퍼) | `scripts/check_boundaries.py`. `memory`의 router 조회는 `scripts/check_memory_structure.sh` |
| `memory/` 기능 폴더 사이 | 폴더끼리도 파일끼리도 서로 물고 물리지 않는다. 여러 기능이 함께 쓰는 코드는 `shared/`에 둔다 ([순서](agents-md-refs/package-boundaries.md)) | `scripts/check_memory_structure.sh` (`make check-boundaries` · CI) |
| DB 스키마 | `app`(계정 `folio_server`)과 `memory`(계정 `folio_memory`) 분리. 스키마 간 외래 키·조인 없음. 연결 값은 문자열 `account` 하나 | `selfhost/db/init.sh` `GRANT` + 마이그레이션 시험 |
| `web/` → 백엔드 | DB·내부망 직접 접근 금지. 같은 도메인의 `/api/*`, `/memory/*`만 호출. 응답 타입은 OpenAPI에서 생성 | `make check-api-types` (CI) |
| 생성·복사 산출물 | `web/src/lib/api/*.gen.ts`, `integrations/*/lib/`, `web/src/content/docs.gen.ts`, `web/public/docs/`는 손으로 고치지 않는다 | `make check-api-types`, `integrations/sync.py --check`, `scripts/sync_site_docs.py --check` |

---

## 3. 어디에 새 코드를 넣나

### 새 `server/` API 추가

1. **약속 먼저**: 경로·응답·인증 경계가 바뀌면 [`docs/CONTRACTS.md`](CONTRACTS.md)를 먼저 고친다.
2. **표가 필요하면**: `server/src/folio_server/db/models.py` → `server/src/folio_server/db/alembic/versions/`에 추가 전용(expand) 마이그레이션 → `uv run pytest tests/test_schema.py`. ([마이그레이션 규칙](agents-md-refs/migrations-and-data.md))
3. **기능 폴더 안에 층별로 작성**: `server/src/folio_server/<기능>/`에 `schemas.py` → `repo.py` → `service.py` → `router.py`. web이 읽는 경로에는 반드시 `response_model=`을 둔다.
4. **앱 등록**: `server/src/folio_server/main.py`에 router 연결.
5. **타입 재생성**: 저장소 루트에서 `make api-types`로 `web/src/lib/api/schema.gen.ts` 갱신. 빠뜨리면 CI `check-api-types`가 실패한다.

### 새 `memory/` 기능·API 추가

1. **약속 먼저**: [`docs/CONTRACTS.md`](CONTRACTS.md) §1~§3 갱신.
2. **표·트리거가 필요하면**: `memory/src/folio_memory_server/db/models.py` → `db/alembic/versions/`에 마이그레이션(트리거·도메인·제약은 SQL에 둔다) → `uv run pytest tests/test_models.py`.
3. **기능 폴더 안에 작성**: `memory/src/folio_memory_server/<기능>/`에 `schemas.py` → `service.py`(또는 일 이름을 붙인 기능 모듈) → `router.py` → `main.py` 등록. DB 조회는 `service.py`나 기능 모듈에 두고 `repo.py`는 만들지 않는다.
4. **비동기 작업이면**: `shared/queue.py`로 작업 넣기, `worker/runner.py`에 처리기 등록. 한 작업 안에서는 `shared/app.py`의 `App` 묶음 하나를 끝까지 쓴다.
5. **MCP·SDK에 열어야 하면**: `memory/src/folio_memory_server/mcp/router.py`와 `memory/sdk/src/folio_memory/` 갱신 뒤 `make sync`, `LLM.md` 갱신.
6. **타입 재생성**: 루트에서 `make api-types` (`memory-schema.gen.ts`).

### 새 AI 회사 추가 (`memory/`)

1. `memory/src/folio_memory_server/providers/`에 구현 파일 추가 (`providers/base.py` 또는 `providers/llm/base.py` 인터페이스 구현).
2. `memory/src/folio_memory_server/providers/registry.py`에 회사 항목과 기본 모델 묶음(`Preset`) 등록.
3. DB 제약(`memory_ai_keys`, `memory_ai_refusals`, `memory_ai_settings`의 허용 회사 목록)을 추가하는 마이그레이션 작성.
4. 사용자 안내 [`docs/guide/ai-models.md`](guide/ai-models.md) 갱신 뒤 `make site-docs`.

### 새 `web/` 화면·기능 추가

1. **API 훅**: `web/src/lib/api/`에 추가. `server` 응답은 반드시 `ServerSchemas[...]`(`src/lib/api/schemas.ts`)를 쓰고, `memory` 응답 모양이 바뀌면 `src/lib/api/memory.ts`와 `components/memory/memory-screens.test.tsx`를 함께 고친다.
2. **부품**: 로그인한 화면은 `src/components/app/`(shadcn `ui/`를 감싼 부품)만 쓴다. 로그인한 화면에서 `@astryxdesign`이나 맨 `<select>`는 `pnpm lint`가 막는다.
3. **경로 등록**:
   - 로그인 없이 열려야 하는 경로라면 `web/src/lib/auth-routes.ts`에 추가하고 서버 데이터를 싣지 않는다.
   - 새 화면은 `web/e2e/design-rules.spec.ts`의 `SCREENS`에 추가해 디자인 규칙 검사를 태운다.
4. **디자인 규칙**: 색·여백·글자 크기는 [`docs/design-system.md`](design-system.md)와 `web/src/app/globals.css` 토큰을 따른다.

### 새 에이전트 연동·SDK 기능 추가

1. 공통 로직은 `memory/sdk/src/folio_memory/`에 **표준 라이브러리만**으로 작성한다. 에이전트별 입출력 차이만 `hooks.py`(`normalize`/`emit`)와 `transcripts.py`에 둔다.
2. 기능 변경이면 `memory/sdk/src/folio_memory/_version.py`, `memory/sdk/pyproject.toml`, 세 플러그인의 `plugin.json`과 `integrations/hermes/plugin.yaml` 버전을 함께 올린다. `kimi.plugin.json`의 버전은 `make sync`가 맞춘다 (`integrations/tests/test_sync_versions.py`가 검사).
3. 루트에서 `make sync`로 `integrations/*/lib/` 복사본을 갱신한다.
4. SDK 함수·환경 변수·MCP 도구가 바뀌면 [`LLM.md`](../LLM.md)와 해당 [`docs/guide/`](guide/) 문서를 고치고 `make site-docs`를 돌린다.

### 새 공개 문서 추가 (`/docs` 웹 반영)

1. `docs/guide/<이름>.md`에 쉬운 한국어로 작성한다. 그림은 `docs/assets/`에 두고 `../assets/<이름>`으로 가리킨다.
2. `scripts/sync_site_docs.py`의 `PAGES`에 `<slug>: "docs/guide/<이름>.md"` 추가.
3. `web/src/lib/site/docs.ts`의 `DOC_TABS`에 메뉴 항목 추가.
4. [`docs/README.md`](README.md) 목록에 추가.
5. 루트에서 `make site-docs` 실행 (`web/src/content/docs.gen.ts`와 `web/public/docs/` 재생성). 빠뜨리면 `scripts/sync_site_docs.py --check`가 실패한다.

---

## 4. 요청 하나 끝까지 따라가기

### 흐름 A: 에이전트가 기억을 꺼낼 때 (`UserPromptSubmit` → 검색)

1. **에이전트 훅**: Claude Code가 `integrations/claude-code/hooks/hooks.json`에 따라 `bin/folio-memory`를 실행한다.
2. **SDK 훅·클라이언트**: `memory/sdk/src/folio_memory/hooks.py`가 에이전트 입력을 표준 모양으로 바꾼 뒤(`normalize`), `client.py`(`recall`)와 `transport.py`가 `POST https://<도메인>/memory/api/memory/recall`을 호출한다.
3. **server 바깥 문**: `server/src/folio_server/memory_gateway/router.py`가 `/memory/{path}`를 받는다. `auth/deps.py`와 `auth/token_auth.py`가 `Authorization: Bearer` 또는 `X-API-Key` 토큰을 sha256 해시로 확인해 계정과 권한을 알아내고, 머리글 `X-Agent-Id`로 밝힌 이름과 토큰에 고정된 이름으로 에이전트를 정해 `Principal`을 만든다. 처음 보는 이름은 에이전트 표(`app.agents`)에 올리고, 꺼 둔 이름은 403으로 막는다.
4. **헤더 교체·전달**: `memory_gateway/service.py`가 바깥에서 들어온 `X-Folio-*`·인증·쿠키 헤더를 모두 지우고, 검증된 `Principal`로 새 `X-Folio-Account`·`X-Folio-Profile-Lock`·`X-Folio-Agent`·`X-Folio-Service-Key` 헤더를 붙여 내부망 `memory`로 보낸다.
5. **memory 인증·프로필 결정**: `memory/src/folio_memory_server/search/router.py`가 `shared/deps.py` → `shared/auth.py`로 서비스 키를 상수 시간 비교하고, `shared/profile.py`가 잠금 프로필 → 요청 프로필 → 저장소 규칙 순으로 프로필을 정한다.
6. **검색·재정렬**: `search/service.py`가 `db/models.py`(`memory_chunks`, `memory_pages`, `memory_episodes`)에서 벡터(HNSW)와 낱말(`pg_bigm`) 후보를 뽑아 RRF로 합치고 재정렬해 응답한다.
7. **출력**: `hooks.py`(`emit`)가 에이전트 규격에 맞춰 맥락을 돌려준다.

### 흐름 B: 대화가 기억 페이지와 브리프로 자랄 때 (`Stop` → 추출 → 드림)

1. **원문 올리기**: `Stop` 훅이 대화 기록의 새 줄만 골라 비밀값을 가린 뒤(`memory/sdk/src/folio_memory/redaction.py`) `POST /memory/api/sessions/{id}/lines`로 보낸다.
2. **덧붙이기·예약**: `memory/src/folio_memory_server/ingest/router.py` → `ingest/lines.py`가 `memory_raw_lines`에 에이전트 이름(`agent`)과 도구(`tool`)를 붙여 중복 없이 덧붙이고, 같은 파일의 `reserve`가 `extract` 작업을 건다. 안 뽑은 사용자 말이 5개 쌓였거나 글이 4만 자를 넘었거나 세션이 끝났으면 지금, 아니면 5분 뒤다(줄이 더 오면 미룬다).
3. **노트 추출**: `worker/runner.py`가 `SKIP LOCKED`로 작업을 임대해 `extract/service.py`를 돌린다. 새 줄과 함께 앞선 대화 10줄과 이 세션에서 이미 뽑은 노트를 모델에 준다. 노트를 `memory_episodes`에 저장하고 `dream` 작업을 30분 뒤로 예약한다("기억해"가 오면 5분 뒤로 앞당긴다).
4. **드림 반영**: `worker/runner.py`가 `pages/dream.py`를 돌린다. 안 읽은 노트와 다시 읽을 때가 된 보류 노트(`pages/marks.py`)를 모아 페이지를 갱신하고, 임베딩을 먼저 받은 뒤 **한 트랜잭션** 안에서 `memory_pages`(version+1), `memory_page_history`, `memory_chunks`, `memory_episode_marks`를 저장한다.
5. **카드 반영**: `pages/cards.py`가 `page_split`·`page_merge`·`page_edit`·`promote_shared`·에이전트 브리프 카드를 자동 반영한다. 공용 브리프(나 프로필)는 드림이 승인 카드 없이 고친다. 고정(`pinned`) 페이지는 건드리지 않는다.
6. **돌아보기**: 안 읽은 노트가 없는 칸에서는 `pages/review.py`가 페이지 몇 장을 함께 보고 겹친 페이지를 합치고 어긋난 줄을 바로잡는다 (노트 없이, 하루에 정해진 횟수까지).
