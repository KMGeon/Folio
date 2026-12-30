# 마이그레이션과 기억 데이터 불변식

이미 돌고 있는 셀프호스트 서버의 자료가 깨지거나 사라지지 않게 지키는 규칙이다. DB 스키마·기억 파이프라인·드림·가리기를 고치기 전에 읽는다.

## 1. 추가 전용(Expand-only) 마이그레이션

- **기존 열·표를 바로 지우거나 이름을 바꾸지 않는다.** 배포 중 새·옛 버전(blue/green)이 같은 DB를 동시에 볼 수 있다.
- 새 열은 기본값이 있거나 `NULL`을 허용하게 추가한다.
- 배포는 새 컨테이너를 띄우기 전에 `folio-server migrate`와 `folio-memory-server migrate`를 먼저 한 번 실행한다. 서버는 DB 판이 자기보다 뒤처져 있으면 뜨지 않는다(로컬 개발은 `MIGRATE_ON_START=1`).
- 되돌리기는 아래로 가는 마이그레이션(downgrade)에 기대지 않고, 업데이트 전 백업으로 되살린다.

### 표를 바꿀 때 빠뜨리지 말 것

| 패키지 | 순서 | 모델-DB 일치 시험 |
|---|---|---|
| `server/` | `db/models.py` 수정 → `db/alembic/versions/`에 다음 번호 SQL + `.py` 추가 (표 이름에 `app.` 명시) | `cd server && uv run pytest tests/test_schema.py` |
| `memory/` | `db/models.py` 수정 → `db/alembic/versions/`에 다음 번호 추가 (트리거·도메인·제약은 SQL에 유지, 모델로 옮기지 않음) | `cd memory && uv run pytest tests/test_models.py` |

## 2. 좁은 DB 권한 함정

- 운영 DB 계정(`folio_server`, `folio_memory`)은 `selfhost/db/init.sh`에서 좁은 권한만 받는다.
  - `public` 스키마에 확장을 새로 만들거나 임시 표를 만드는 권한이 없다.
  - `vector`, `pg_bigm` 확장은 `public`에 미리 설치되므로 마이그레이션이 확장을 새로 `CREATE EXTENSION`하려다 권한 오류가 나지 않게 `IF NOT EXISTS`·이미 존재 시 건너뛰기를 유지한다.
- 트리거 함수에는 `search_path`를 고정해 둔다 (`memory` 0002 마이그레이션 참고).
- `memory/`에서 raw SQL 문자열은 마이그레이션, `admin/doctor.py`, `db/move_to_schema.sql`에만 둔다. 나머지는 SQLAlchemy 모델 + `select()`를 쓴다.

## 3. 기억 원문 덧붙이기만(Append-only) 불변식

- `memory_raw_lines`와 `memory_episodes`는 **덧붙이기만** 허용한다. 일반 경로에서 `UPDATE`나 `DELETE`를 실행하면 DB 트리거가 막는다.
- **유일한 예외**: `memory/src/folio_memory_server/privacy/service.py`.
  - 가리기(`redact`): 한 트랜잭션 안에서 `SET LOCAL folio.redact = 'on'`을 켠 뒤 에피소드·조각·연결된 페이지·이력·드림 요약·카드·브리프·프로필 줄·스탠드업에서 문구를 가린다.
  - 지우기(`purge`, 계정·프로필 삭제): `SET LOCAL folio.purge = 'on'` 안에서만 허용한다.
- 다른 모듈에 `folio.redact`나 `folio.purge`를 복사해 우회로를 만들지 않는다.

## 4. 드림·AI 설정 불변식

- **버전 보존**: 드림은 페이지를 덮어쓸 때 `version + 1`을 올리고 이전 `current`를 `memory_page_history`에 반드시 남긴다.
- **고정(`pinned`) 페이지**: 고정된 페이지는 드림이 수정하지 않고, 해당 페이지를 건드리는 카드도 만들거나 반영하지 않는다.
- **`entity/me` 격리(R1)**: 주인 본인 페이지(`entity/me`)는 `personal` 프로필에만 둔다. 공용(`NULL`) 승격 금지. 코드나 프롬프트에 특정 사람 이름을 적지 않는다.
- **한 트랜잭션 반영**: 드림은 바꿀 페이지의 임베딩을 먼저 받아 둔 뒤, 페이지·이력·조각·`memory_episode_marks`를 한 트랜잭션에 저장한다. 임베딩이 실패하면 노트 표시를 바꾸지 않고 다음 실행으로 미룬다.
- **단일 `App` 묶음**: 한 요청·한 작업은 시작할 때 받은 `App`(DB + AI 모델 묶음) 하나를 끝까지 쓴다. 중간에 설정을 다시 읽으면 벡터 차원과 모델 이름이 어긋난다.
- **모델 부재 시 가짜 대체 금지**: 운영에서 AI 키가 없으면 가짜 모델로 대체하지 않는다. 대화는 쌓이고 추출·드림은 대기열에 남으며 검색은 낱말로만 돈다.
