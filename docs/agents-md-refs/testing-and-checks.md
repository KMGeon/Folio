# 검증과 테스트 기준

작업 중에는 바뀐 부분만 빠르게 확인하고, 푸시 전에는 바뀐 패키지의 전체 검사를 돌린다.

## 1. 작업 단계별 실행 명령

| 시점 | 명령 (저장소 루트) | 하는 일 |
|---|---|---|
| 작업 중 | 해당 폴더의 단일 시험 (`pytest <파일>`, `pnpm test <파일>`) | 방금 고친 동작만 빠르게 확인 |
| 푸시 전 | `make check-changed` | `origin/main` 대비 바뀐 파일에 해당하는 패키지·공통 검사만 실행 |
| PR 직전 / 큰 변경 | `make check` | 공개 검사 · 경계 검사 · 저장소 공통 · `memory` · `server` · `api-types` · `web` 전체 |
| 웹 화면·디자인 변경 | `make e2e` | 빌드한 `web`을 Playwright로 열어 `design-rules.spec.ts`와 흐름 확인 |
| `memory/sdk`·`integrations` 변경 | `make sync` 후 `make test-integration` | 플러그인 복사본 일치 + docker compose 통합 시험 |

- 훅이나 검사가 실패하면 원인을 고친다. `--no-verify`로 넘기지 않는다.
- 같은 검사가 원인 불명으로 두 번 연속 실패하면 억지로 우회하지 말고 멈춰서 보고한다.
- PR 본문에는 **지금 `HEAD`에서 실제로 돌린 결과 숫자**만 적는다. 못 돌린 항목은 "미검증"과 이유를 적는다.

## 2. 테스트 작성 원칙

모든 수정마다 기계적으로 테스트 파일을 늘리지 않는다. 다음 중 하나를 막을 때만 테스트를 추가하고, 새 파일보다 기존 기능 테스트 파일에 케이스를 먼저 더한다.

| 꼭 테스트로 고정할 영역 | 예시 |
|---|---|
| 데이터 손실·불변식 깨짐 | 원문 덧붙이기만 위반, `redact`/`purge` 누락, `pinned` 페이지 수정, `entity/me` 공용 승격 |
| 인증·권한·보안 경계 | 외부 `X-Folio-*` 헤더 주입 차단, 쿠키 `Origin` 검사, 잠금 토큰의 타 프로필 403, `/api/memory/ai` 에이전트 토큰 403 |
| DB 모델 ↔ 마이그레이션 일치 | `server/tests/test_schema.py`, `memory/tests/test_models.py` |
| 패키지·API 계약 | `scripts/check_boundaries.py`, OpenAPI 생성 타입(`make check-api-types`), SDK 동기화(`integrations/sync.py --check`) |
| 동시성·중복 방지·파서 | `idempotency_key` 중복 무시, 작업자 `SKIP LOCKED` 임대, 에이전트 transcript 파서, 비밀값 가리기 정규식 |

### 피해야 할 테스트 (안티패턴)

- **가짜 객체 호출 여부만 확인하는 테스트**: 내부 함수가 몇 번 불렸는지만 세고 실제 결과(DB 행, HTTP 응답, 출력 파일)를 검증하지 않는 테스트.
- **상수·문구·목록만 박아 두는 테스트**: 사소한 문구 수정마다 깨지기만 하고 버그를 못 잡는 테스트.
- **구현을 그대로 복사해 기대값을 계산하는 테스트**: 기대값은 사람이 읽고 검증할 수 있는 구체적 값으로 적는다.
- **외부 시간·외부 네트워크에 의존하는 테스트**: `server`·`memory` 시험은 로컬 Postgres 컨테이너와 가짜 AI 모델(`MEMORY_FAKE_MODELS`)로 결정적으로 돌린다.

## 3. 환경 준비

- `server`·`memory` 시험은 실제 PostgreSQL 컨테이너(`folio-memory-postgres:0.8.7-bigm`)를 띄우므로 Docker가 켜져 있어야 한다.
  ```bash
  docker build -t folio-memory-postgres:0.8.7-bigm memory/docker/postgres
  ```
- 이미 떠 있는 시험 DB를 쓸 때(`SERVER_TEST_DATABASE_URL` 등)는 **절대 운영 DB 주소를 넣지 않는다** (시험마다 표를 비운다).
- `web` E2E는 실제 백엔드 대신 `web/e2e/fake-server.ts`를 띄우므로 실제 사용자 데이터나 비밀값이 들어가지 않는다.

## 4. 검색·프롬프트 변경 시 실측

- `memory/src/folio_memory_server/search/service.py`의 순위 계산이나 `providers/llm/prompts.py`의 지시문을 바꿀 때는 단위 시험 통과만으로 끝내지 않는다.
- `bench/` 또는 실제 질문 세트로 변경 전·후 점수를 재고 PR 본문에 숫자를 적는다.
