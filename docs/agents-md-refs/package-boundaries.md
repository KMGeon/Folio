# 패키지·층 경계 규칙

Folio는 한 저장소 안에 독립된 패키지 여러 개를 둔다. 경계를 어기면 배포 이미지·잠금 파일·권한 모델이 함께 깨진다.
이 문서의 import·층 규칙은 [`scripts/check_boundaries.py`](../../scripts/check_boundaries.py)와 [`scripts/check_memory_structure.py`](../../scripts/check_memory_structure.py)가 기계적으로 검사한다.

## 1. 패키지 간 의존 방향

```
web ──HTTP──▶ server ──HTTP──▶ memory ──▶ PostgreSQL (schema memory)
                │                 ▲
                ├──▶ memory/sdk ──┘ (가리기 규칙만 파이썬 import)
                └──▶ PostgreSQL (schema app)

integrations/*/lib/ ◀──(sync.py 복사)── memory/sdk (표준 라이브러리만)
```

| 패키지 | 가져와도 되는 내부 코드 | 절대 가져오면 안 되는 것 |
|---|---|---|
| `server/` (`folio_server`) | 자기 패키지, `folio_memory`(`memory/sdk`의 가리기·클라이언트) | `folio_memory_server`, `memory/src/**`, `web/**` |
| `memory/` (`folio_memory_server`) | 자기 패키지, `folio_memory`(`memory/sdk`의 가리기 규칙) | `folio_server`, `server/src/**`, `web/**` |
| `memory/sdk/` (`folio_memory`) | 파이썬 표준 라이브러리, 자기 패키지 | 외부 서드파티 패키지 전부, `folio_server`, `folio_memory_server` |
| `web/` | 자기 `src/`와 `web/package.json` 패키지 | DB 직접 접근, 로그인한 화면에서 `@astryxdesign` |
| `integrations/` | 자기 껍데기와 `lib/`(자동 복사본) | `server/`, `memory/src/` 직접 참조 (`lib/` 수동 편집 금지) |

겹치는 작은 코드(로그 설정, 간단한 유틸 등)를 나누기 위해 새 공용 패키지를 만들지 않는다. `server`와 `memory`는 각자 둔다.

## 2. 앱 내부 층 규칙 (`server/` · `memory/` 공통)

```
server   main.py ──▶ <기능>/router.py ──▶ <기능>/service.py ──▶ <기능>/repo.py ──▶ db/
memory   main.py ──▶ <기능>/router.py ──▶ <기능>/service.py · 기능 모듈 ──▶ db/
```

`server`는 `router → service → repo → db`, `memory`는 `router → service·기능 모듈 → db`. router는 DB를 직접 조회하지 않고, 하위 층은 router를 import하지 않는다.

1. **하위 층에서 `router` import 금지**: `db/`, `shared/`, `providers/`, `worker/`, 그리고 모든 `repo.py`·`service.py`·`schemas.py`는 어떤 `router` 모듈도 import하지 않는다.
2. **다른 기능의 `router` import 금지**: 한 기능의 `router.py`는 다른 기능의 `service`·`deps`·`schemas`만 부른다.
   - 허용된 예외 둘:
     - `memory`의 `mcp/router.py`: MCP 도구가 기능 라우터 함수를 그대로 재사용한다.
     - `server`의 `accounts/router.py` → `auth/password_router.py`: 비밀번호 초기화 헬퍼 공유 (추후 `auth/passwords.py`나 `auth/service.py`로 이동 대상).
3. **`server`의 `repo.py`는 자기 기능 테이블만 다룬다**: 다른 기능의 데이터가 필요하면 그 기능의 `service`(또는 `deps`)를 부른다.
4. **`memory`에는 `repo.py`가 없다**: DB 조회는 `service.py`나 일 이름을 붙인 기능 모듈(`pages/briefs.py`, `admin/stats.py` …)에 둔다. 드림·검색처럼 조회와 계산이 한 트랜잭션에 얽힌 일이 많아 층을 하나 더 두지 않는다.
5. **`memory`의 폴더와 파일은 서로 물고 물리지 않는다**: 오른쪽 묶음이 왼쪽 묶음만 부른다.
   `config` · `db` → `providers` → `shared` → `ingest` · `ai` · `admin` · `standup` · `worklog` → `extract` · `pages` · `search` → `ask` · `privacy` → `worker` · `mcp` → `container` → `main` → `cli`

4·5번과 `memory` router의 직접 조회는 `scripts/check_memory_structure.sh`가 막는다. 함수 안쪽 import와 `TYPE_CHECKING`도 세고 예외 목록은 없다.
`server`의 router 조회는 아직 자동으로 막지 않는다.

## 3. DB 스키마 경계

- `server`는 `schema app`(계정 `folio_server`), `memory`는 `schema memory`(계정 `folio_memory`)만 읽고 쓴다.
- 두 스키마 사이에 외래 키·SQL 조인·교차 스키마 쿼리를 두지 않는다.
- 두 서비스를 잇는 연결 고리는 문자열 `account`(`app.accounts.memory_account` ↔ `X-Folio-Account`) 하나다.

## 4. 한 곳을 고치면 반드시 다시 만드는 파일

| 바꾼 원본 | 실행 명령 (루트) | 자동 생성 파일 (수동 편집 금지) | 막는 검사 |
|---|---|---|---|
| `server/`·`memory/` API 스키마·경로 | `make api-types` | `web/src/lib/api/schema.gen.ts`, `memory-schema.gen.ts` | `make check-api-types` |
| `memory/sdk/src/folio_memory/**` | `make sync` | `integrations/{claude-code,codex,antigravity,hermes,kimi}/lib/` | `python3 integrations/sync.py --check` |
| `docs/guide/*.md`, `selfhost/README.md`, `integrations/hermes/README.md`, `CHANGELOG.md`, `integrations/CHANGELOG.md` | `make site-docs` | `web/src/content/docs.gen.ts`, `web/public/docs/assets/` | `python3 scripts/sync_site_docs.py --check` |

## 5. 기계 검사 실행

```bash
make check-boundaries                    # 아래 둘을 함께
scripts/python.sh scripts/check_boundaries.py  # 패키지·층·SDK 표준 라이브러리 경계
./scripts/check_memory_structure.sh      # memory 안쪽: 폴더·파일 순환, router의 DB 직접 조회
```

새 예외를 허용 목록에 추가하기 전에, 공유 로직을 `service.py`나 `shared/`로 내려 경계를 지킬 수 있는지 먼저 본다.
