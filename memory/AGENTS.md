# memory — 작업 안내

패키지 `folio-memory-server` (`src/folio_memory_server`). 바깥 포트 없이 compose 내부망에서만 돈다. 바깥 문은 server(`/memory/*` → 여기).
약속은 `docs/CONTRACTS.md` §1~§3. 경로는 `/api/memory/...` (예외 `/api/sessions/{id}/lines`, `/mcp`, `/health`).

## 폴더 (기능별, DESIGN §2.3)

| 폴더 | 하는 일 | 주요 파일 |
|---|---|---|
| `main.py` | 앱 조립 (기능마다 router 하나). 새 설치는 `folio_memory_server.main:app`을 쓰고, `api/app.py`는 전에 설치한 서버가 뜨는 경로라 남겨 둔다 | |
| `config.py` · `container.py` · `cli.py` | 환경 변수 · 실행 묶음(DB+모델) 만들기 · 명령 | |
| `db/` | 엔진·세션(`pool.py`), 표 모델(`models.py`), Alembic | |
| `shared/` | 여러 기능이 함께 쓰는 것: 인증·키(`auth.py`)와 그 의존성(`deps.py`), profile 결정(`profile.py`), 사용량 기록(`metering.py`), 작업 큐 넣기(`queue.py`), 가린 자리에 남는 글(`mask.py`), 실행 묶음의 모양(`app.py`)과 보관(`state.py`) | |
| `ingest/` | 세션 원문 줄 쓰기와 추출 예약(`lines.py`), 에피소드 쓰기(덧붙이기만)·읽기, 색인 조각 | `router.py` `lines.py` `episodes.py` `chunks.py` |
| `extract/` | 세션 원문 → 노트. 앞선 대화를 함께 주는 일도 여기 (언제 뽑을지는 `ingest/lines.py`의 `reserve`) | `service.py` |
| `search/` | 벡터 + pg_bigm 후보와 등수, RRF + 재정렬, 주입 기준 판정, 색인 다시 만들기, 찾기 한 번에 한 줄 남기기(`recalls.py`, 찾은 말은 적지 않음) | `router.py` `service.py` `candidates.py` `gate.py` `reindex.py` |
| `pages/` | 주제 페이지 읽기·고정과 브리프 화면·직접 고치기(`service.py`), 브리프, 승인 카드, 드림, 돌아보기, 노트 표시, 나 프로필, 드림 기록 | `router.py` `service.py` `briefs.py` `cards.py` `dream.py` `review.py`(겹치고 어긋난 페이지 돌아보기) `page_edits.py`(본문 고치기 규칙) `changes.py`(드림이 바꾼 것 읽기, `/dream`) `line_diff.py`(바뀐 줄 고르기) `marks.py`(노트 표시·보류 규칙) `profile_lines.py`(규칙) `profile_store.py`(저장) |
| `ask/` | 기억에 물어보기: 찾기 한 번 + AI 한 번으로 한 문장 답과 근거(`service.py`), 추천 질문(`suggestions.py`, 이 프로세스의 메모리에만). 물은 말과 답은 저장하지 않는다 | `router.py` `service.py` `suggestions.py` |
| `standup/` | 하루 스탠드업 읽기·만들기·고치기, 시간대별 활동과 추이 | `router.py` `service.py` |
| `worklog/` | 한 일(`/worklog`): 세션 원문 → 대화별 조각 → 하루 → 주. AI는 무슨 일이었는지만 적고 시각·저장소·PR 번호는 코드가 근거 줄에서 정한다 | `router.py` `service.py`(읽기·만들기 요청·예약) `day.py` `week.py`(작업) `lines.py`(셀 대화 고르기) `pieces.py`(줄 → 조각) `clock.py`(새벽 4시, 걸린 시간) `store.py`(저장·잠금·가리기) |
| `privacy/` | 가리기·지우기 (**purge는 `privacy/service.py`가 유일한 경로**) | `router.py` `service.py` |
| `worker/` | 작업자(`runner.py`: SKIP LOCKED, 임대·심장박동, SIGTERM)와 살아 있다는 신호(`presence.py`). 작업 넣기는 `shared/queue.py` | |
| `admin/` | 저장 상태 점검(`doctor.py`), 제 일을 하고 있는지의 판정(`checks.py`, `/checks`), 사용량과 비용·에이전트마다의 쓰임(`usage.py`, `/usage` `/usage/agents`), `/health` `/stats` `/profiles`의 조회(`stats.py`) | `router.py` |
| `mcp/` | MCP 입구 (`/mcp`, 도구 7개) | |
| `ai/` | 웹에서 고르는 AI 회사·모델·키: 읽기(`config.py`), 암호화(`crypto.py`), 다시 켜지 않고 갈아 끼우기(`runtime.py`), 검색용 모델 바꾸기(`reindex.py`) | `router.py` `service.py` |
| `providers/` | OpenAI · Anthropic · Gemini · Voyage · 가짜 모델. 회사를 더하려면 파일 하나 + `registry.py` 한 줄 + 마이그레이션의 회사 목록. 모델의 공개 단가는 `prices.py`에 있다 (모델을 더하면 단가도 더한다. 없으면 비용이 "모름") | |

층: `server`는 `router → service → repo → db`, `memory`는 `router → service·기능 모듈 → db`. router는 DB를 직접 조회하지 않고, 하위 층은 router를 import하지 않는다. 다른 기능의 router도 부르지 않는다 (MCP만 예외로 기능 router 함수를 다시 쓴다).

- DB 조회는 `service.py`나 일 이름을 붙인 기능 모듈(`briefs.py` · `episodes.py` · `stats.py` …)에 둔다. `repo.py`는 만들지 않는다.
- 기능 폴더끼리도 파일끼리도 서로 물고 물리지 않는다. 오른쪽 묶음이 왼쪽 묶음만 부른다:
  `config` · `db` → `providers` → `shared` → `ingest` · `ai` · `admin` · `standup` · `worklog` → `extract` · `pages` · `search` → `ask` · `privacy` → `worker` · `mcp` → `container` → `main` → `cli`
- 순환이 생기면 함께 쓰는 코드를 왼쪽 폴더(대개 `shared/`)로 내린다. 함수 안쪽 import나 `TYPE_CHECKING`으로 가려도 검사가 센다.
- 검사: 저장소 루트에서 `./scripts/check_memory_structure.sh` (`make check-boundaries`와 CI에 들어 있다).

## DB (CONTRACTS §1)

- 스키마 `MEMORY_DB_SCHEMA`(기본 `memory`). 연결은 `search_path=memory,public`, Alembic 기록표도 `memory`. `public`으로 두면 스키마를 따로 만들지 않고 public을 쓴다. public에 표가 있는데 `MEMORY_DB_SCHEMA`의 스키마가 비어 있으면 `migrate`가 멈추고 할 일을 알려 준다 (빈 DB로 뜨지 않게).
- 밀린 마이그레이션은 하나씩 커밋한다 (`alembic/env.py`). 한 파일 안에서는 드림과 같은 순서로 표를 잠근다: 페이지 → 조각·노트·표시.
- 계획기 설정(`jit`, `random_page_cost`)은 `db/pool.py`의 `PLANNER`가 연결마다 건다. 문장마다 따로 끄지 않는다. 느린 문장을 고치기 전·후의 숫자는 `docs/PERFORMANCE.md`에 있다.
- 확장(vector·pg_bigm)은 public에 미리(운영은 `selfhost/db/init.sh`). 이미 있으면 마이그레이션이 건드리지 않아 일반 계정으로도 `migrate`가 된다.
- 표를 바꾸면: `db/models.py` 고침 → `db/alembic/versions/`에 새 마이그레이션 → `tests/test_models.py`(모델 = DB) 통과 확인.
- 트리거·도메인·검사 규칙(덧붙이기만, `entity/me`는 `personal`에만 등)은 마이그레이션 SQL에 둔다. 모델로 옮기지 않는다. 트리거 함수는 search_path를 고정해 둔다(0002).
- SQL 문자열은 마이그레이션, `admin/doctor.py`에만. 나머지는 모델 + `select()`.

## 인증 (CONTRACTS §2)

- 서비스 (server가 부르는 길): `X-Folio-Service-Key` = `MEMORY_SERVICE_KEY` (상수 시간 비교)일 때만 `X-Folio-Account` 등으로 Principal. 틀리거나 계정이 없으면 401. 서비스 키 없이 온 `X-Folio-*`는 무시.
- memory 키: `X-API-Key` / `Authorization: Bearer` = `memory_keys`(`create-key`) 또는 `MEMORY_ADMIN_KEY`. memory를 따로 띄울 때와 시험에 쓴다. `selfhost/`는 쓰지 않는다.

## AI 설정

- 순서: 웹에서 저장한 값(`memory_ai_settings`·`memory_ai_keys`) → 환경 변수(`ANTHROPIC_API_KEY`·`VOYAGE_API_KEY`·`OPENAI_API_KEY`·`GEMINI_API_KEY`).
- 저장한 키는 `MEMORY_SECRET_KEY`(32자 이상)로 암호화한다. 이 값이 없으면 웹에서 키를 저장할 수 없고, 바꾸면 키를 다시 넣어야 한다.
- 회사 하나를 고르면 정해지는 기본 모델은 `providers/registry.py`의 `Preset`에 있다. 처음 설정(`service.setup`)만 쓰고, 이미 설정한 서버는 기본값을 바꿔도 그대로다.
- 모델이 없으면 가짜로 대신하지 않는다. 대화는 쌓이고 추출·드림은 대기열에서 기다리며, 검색은 낱말로만 한다.
- 회사의 상태(정상·잔액 없음·키 거절…)는 `ai/status.py`가 정한다. 평소에 부른 결과로 저절로 정해지므로 때마다 도는 점검을 따로 두지 않는다. 모델 목록은 잔액이 0이어도 답하니 점검에는 `Provider.ping`을 쓴다.
- 한 요청·한 작업은 `A()`나 작업자가 준 묶음(`App`) 하나로 끝까지 한다. 도중에 다시 받으면 벡터와 모델 이름이 어긋난다.
- 검색용 모델을 바꾸면 `switch_index` 작업이 `embedding_next`를 채우고, 다 차면 색인과 설정을 한 트랜잭션에서 바꾼다.

## 설치마다 다른 값

- `MEMORY_TIMEZONE`: 스탠드업·활동·한 일의 하루 경계 (한 일의 하루는 새벽 4시에 바뀐다). server의 `FOLIO_TIMEZONE`과 같게 둔다.
- `MEMORY_LANGUAGE`: 기억을 쓰는 말. 기본(한국어)이면 재 둔 지시문 그대로다.
- 주인 본인 페이지는 누구에게나 `entity/me`다. 사람 이름을 코드·지시문에 넣지 않는다.
- 배포의 DB 계정은 권한이 좁다(`selfhost/db/init.sh`: 임시 표도 못 만든다). 마이그레이션은 그 권한으로 시험한다.

## 작업자

- `folio-memory-server worker`: 여러 개 띄워도 된다. 임대 `MEMORY_JOB_LEASE_SECONDS`(기본 900) 안에 심장박동이 없으면 다른 작업자가 다시 가져간다.
- 작업과 따로 도는 실이 30초마다 `memory_workers`에 신호를 남긴다. 점검(`/checks`)은 3분 넘게 신호가 없으면 멈춘 것으로 본다.
- 실패한 까닭은 `ProviderError.reason`으로 종류만 가려 `memory_jobs.failure`에 남긴다. `last_error`에는 기억 내용이 섞일 수 있어 화면에 보내지 않는다.
- SIGTERM이면 지금 작업을 끝내고 0으로 끝난다. `MEMORY_WORKER_STOP_TIMEOUT_SECONDS`(기본 240) 안에 안 끝나면 작업을 바로 대기로 되돌리고 끝낸다 → compose `stop_grace_period`(300초)보다 작게 둔다. compose에서는 `exec`로 띄운다.
- 배포 전 한 번: `folio-memory-server migrate` (여러 번 돌려도 같음, `MEMORY_DB_SCHEMA` 사용). API는 `uvicorn folio_memory_server.main:app` 8000번, `GET /health`.

## 명령 (memory/ 에서)

```
uv sync
uv run ruff check --config ../ruff.toml . && uv run ruff format --config ../ruff.toml --check src tests scripts
uv run pyright
uv run pytest -q                     # 실제 Postgres 컨테이너 (이미지 folio-memory-postgres:0.8.7-bigm), 가짜 모델
uv run pytest tests/integration      # docker compose 스택 (약 2분)
uv run python scripts/bench.py       # 2만 건 넣고 0001(before)·최신(after) 지연 비교 → docs/PERFORMANCE.md
uv run python scripts/dream_eval.py --times 3     # 드림이 나 프로필과 페이지를 규칙대로 쓰는지 실제 모델로 재기 (구독 CLI) → docs/PERFORMANCE.md
uv run python scripts/flow_eval.py   # 지어낸 대화를 추출 → 드림 → 훅과 같은 검색까지 돌려 답에 필요한 값이 남는지 잰다 (대역 모델) → docs/PERFORMANCE.md
uv run python scripts/worklog_eval.py             # 지어낸 하루의 대화로 한 일을 있었던 대로 정리하는지 실제 모델로 재기 (구독 CLI) → docs/PERFORMANCE.md
uv run python scripts/worklog_eval.py --busy      # 대화 24개를 하루에 몰아넣은 상황 하나만 (출력 한도 WORK_TOKENS를 볼 때)
uv run python scripts/worklog_eval.py --big       # 조각 70개를 하루로 합치는 답만 (WORK_DAY_SYSTEM을 고칠 때)
```

- 이미지가 없으면: `docker build -t folio-memory-postgres:0.8.7-bigm docker/postgres`.
- SDK(`sdk/`)를 고쳤으면 저장소 루트에서 `python integrations/sync.py`.
- 검색 순위(`search/service.py` · `search/candidates.py`)나 지시문(`providers/llm/prompts.py`)을 바꾸면 실제 데이터로 다시 재고 PR에 숫자를 적는다.
