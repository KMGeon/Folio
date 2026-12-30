# server — 작업 안내

Folio의 바깥 문(`folio-server`). 로그인·토큰·권한, 우편함, 예약 작업을 맡고 `/memory/*`는 memory 서비스로 그대로 넘긴다.
설계는 `docs/DESIGN.md`, 폴더끼리의 약속은 `docs/CONTRACTS.md` (어기려면 그 문서를 먼저 고친다).

## 폴더

| 폴더 | 하는 일 |
|---|---|
| `src/folio_server/main.py` · `config.py` | 앱 조립 · 환경 변수 |
| `db/` | 비동기 엔진(psycopg 3, `search_path=app,public`) · 모델 · Alembic (기록표도 schema app) |
| `auth/` | Google 로그인(code+PKCE), Google 키가 없으면 아이디·비밀번호(`password_router.py` · `passwords.py` · `throttle.py`) · 쿠키 세션 · API 토큰 · 권한 · `/api/me` · `/api/tokens` |
| `agents/` | 에이전트 표(`app.agents`) · 이름 형식 · 요청의 에이전트 정하기(`X-Agent-Id`, `auth/deps.py`의 `memory_agent`가 부른다) · 끄기·켜기 · 마지막 접속 |
| `accounts/` | 계정 목록 · 역할 바꾸기 · 마스터 지정 (`python -m folio_server.accounts.bootstrap EMAIL`) |
| `memory_gateway/` | `/memory/{path}` → memory, 서비스 머리글(`X-Folio-*`) 붙이기 |
| `inbox/` | 에이전트 우편함 (`/mcp/inbox*`, `/api/inbox/*`, 웹훅) |
| `jobs/` | 작업 목록(`catalog.py`) · 감시 · 알림 메일 · 장비 타이머 파일 (`python -m folio_server.jobs.units --jobs-file F --host K --out DIR`) |
| `usage/` | `/api/usage` = memory `/api/memory/usage` |
| `mcp/` | 클라우드 커넥터 MCP (`/mcp/connector`) |
| `mem0_compat/` | **없앨 예정.** 옛 mem0ai 클라이언트(Hermes)용 mem0 경로 4개 → memory. 부를 때마다 `app.mem0_compat_calls`에 세고 `mem0_compat_used` 로그를 남긴다. 0이 이어지면 패키지·`main.py` 한 줄·0002 표를 지운다 |
| `cli.py` | `folio-server reset-password` · `folio-server migrate` (배포가 copy를 바꾸기 전에 일회용 컨테이너로 돌림) |
| `shared/` | 이 앱 안에서만 쓰는 공통 코드 (오류, 행 변환). 비밀값 가리기는 memory SDK(`folio_memory.redaction`) 것을 쓴다 |
| `scripts/import_supabase.py` | 옛 Supabase 자료 → schema app (한 번 쓰는 이전 도구) |
| `jobs.example.toml` | 작업 파일 예시 (실제 파일은 배포 쪽, `FOLIO_JOBS_FILE`) |
| `legacy-supabase/` | 옛 Supabase SQL (읽기 전용 기록) |

층 규칙: `router → service → repo → db`. 다른 기능은 그 기능의 `service`(또는 `deps`)만 부른다.
memory 서버 코드는 import하지 않는다. memory의 약속인 SDK(`memory/sdk`, 경로 의존)만 쓴다.

## 명령 (`server/`에서)

```bash
uv sync                      # 설치
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest -q             # 실제 PostgreSQL 컨테이너를 띄운다 (이미지 folio-memory-postgres:0.8.7-bigm)
uv run folio-server openapi  # OpenAPI 문서(JSON). web 타입이 여기서 나온다
```

- web이 읽는 경로는 응답 모델(`<기능>/schemas.py`, `response_model=`)을 둔다. 응답 모양을 바꾸면 저장소 루트에서 `make api-types`로 web 타입을 다시 만들어 같이 커밋한다 (CI `make check-api-types`).

- 이미지가 없으면: `docker build -t folio-memory-postgres:0.8.7-bigm ../memory/docker/postgres`
- server 이미지: 저장소 루트에서 `docker build -f server/Dockerfile .` (제외 목록은 `server/Dockerfile.dockerignore`)
- 이미 떠 있는 DB를 쓰려면 `SERVER_TEST_DATABASE_URL=postgresql://...` (시험마다 app.* 표를 비운다. 운영 DB에 절대 쓰지 않는다)

## 표를 바꿀 때

1. `db/models.py`를 고친다.
2. `db/alembic/versions/`에 다음 번호의 마이그레이션을 쓴다 (SQL 파일 + 그것을 실행하는 .py, 0001처럼). 표 이름은 `app.`을 붙인다.
3. `uv run pytest tests/test_schema.py` — 모델과 DB가 어긋나면 실패한다.
4. 배포는 `folio-server migrate`로 적용한 뒤 copy를 바꾼다. 서버는 schema가 자기보다 뒤처져 있으면 뜨지 않는다 (로컬은 `MIGRATE_ON_START=1`).
   추가만 하는 변경(expand)으로 쓴다: blue·green 두 copy가 같은 DB를 본다.

## 환경 변수

`SERVER_DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`(둘 다 넣거나 둘 다 비움), `FOLIO_SETUP_CODE`, `FOLIO_OWNER_NAME`·`FOLIO_HUMAN_DESK`·`FOLIO_TIMEZONE`(에이전트 규칙과 화면이 쓰는 주인 이름·사람 창구·시간대), `FOLIO_PUBLIC_URL`, `FOLIO_ALLOWED_EMAILS`,
`MEMORY_URL`(기본 `http://memory:8000`), `MEMORY_SERVICE_KEY`, `FOLIO_SLOT`·`FOLIO_ROUTER_MAP`(blue/green, map 줄은 `server <slot>`),
`FOLIO_JOBS_FILE`, `MEM0_COMPAT_PROFILES`(JSON, agent_id → profile), 그 밖은 `config.py`. 값은 환경 변수로만 넣는다 (`selfhost/setup.sh`가 `selfhost/.env`에 만든다).

## 지킬 것

- 비밀값·실제 IP·이메일·호스트 이름을 코드·시험·커밋에 넣지 않는다. 시험 주소는 `100.64.0.x`·`192.0.2.x`, 이메일은 `@example.com`.
- 토큰은 sha256 해시만 저장한다 (옛 Supabase와 같은 방식이라 옮긴 토큰이 그대로 쓰인다). 원문은 만들 때 한 번만 보여 준다.
- 쿠키로 오는 상태 변경(POST/PUT/PATCH/DELETE)은 `Origin`이 `FOLIO_PUBLIC_URL`과 같아야 한다 (`auth/deps.py`).
- `/memory/*`로 들어온 `X-Folio-*`·인증·쿠키 머리글은 memory에 넘기지 않는다.
- 외부 에이전트가 쓰는 경로(`/mcp/inbox*`, `/api/jobs*`, `/api/job-hosts/*`)의 모양은 바꾸지 않는다.
