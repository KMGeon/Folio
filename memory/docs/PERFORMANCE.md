# 성능 (읽기 경로)

> 2026-12-21 측정. 숫자는 모두 이 날 실제로 돌린 결과다. 다시 재려면 `uv run python scripts/bench.py`.

## 잰 방법

| 항목 | 값 |
|---|---|
| 기계 | Apple M3 Pro 노트북 (macOS), 다른 작업이 같이 돌던 상태 → 흔들림이 있다 |
| DB | Docker `folio-memory-postgres:0.8.7-bigm` (PostgreSQL 17.12 + pgvector 0.8.7 + pg_bigm), 스키마 `memory` |
| 데이터 | 에피소드 20,000 (계정 3개: `bench` 약 80%, `other` 약 20%, `tiny` 50개 = 가장 오래된 id), 페이지 1,000, 조각 21,000 (1024차원 무작위 단위 벡터), 에피소드 절반 `used` 표시, 10% `kept` |
| 호출 | 같은 프로세스 FastAPI `TestClient` → HTTP 처리 + DB. 질의 임베딩은 가짜 모델(약 2ms), 리랭커 없음 |
| 비교 | 같은 DB·같은 데이터에서 마이그레이션 `0001`(before)과 `0002`(after)를 **번갈아 3판**, 판마다 요청별 100회(데우기 5회 뺌) → 300개로 p50·p95 |

## 결과 (최종: 색인 0002 + 값마다 계획)

| 요청 | before p50 | before p95 | after p50 | after p95 |
|---|---:|---:|---:|---:|
| POST /recall (profile=personal) | 50.24 | 64.43 | 48.3 | 63.12 |
| POST /recall (profile=work, type=work) | 22.5 | 35.33 | 18.03 | 31.8 |
| GET /episodes (첫 쪽) | 4.68 | 9.19 | 4.38 | 8.16 |
| GET /episodes (before_id 중간) | 5.83 | 9.38 | 4.55 | 8.89 |
| GET /episodes (profile=side) | 5.59 | 9.29 | 4.53 | 9.56 |
| GET /episodes (q=단어) | 13.15 | 25.83 | 7.1 | 12.66 |
| GET /episodes (kind=event) | 4.67 | 7.84 | 4.46 | 7.93 |
| GET /episodes (작은 계정, 50개) | 5.09 | 8.55 | 4.31 | 5.82 |
| GET /episodes (q=드문 글자) | 19.67 | 25.5 | **4.36** | **10.24** |
| GET /brief | 3.48 | 5.28 | 3.6 | 6.76 |
| GET /stats | 12.5 | 19.86 | 10.04 | 21.86 |

(ms. 두 열 모두 값마다 계획 고침(아래 2번)이 들어간 같은 코드. 다른 것은 색인뿐: before = 0001, after = 0002.)

### 한 판 앞: 색인만 넣었을 때 (값마다 계획 고침 전)

| 요청 | before p50 | before p95 | after p50 | after p95 |
|---|---:|---:|---:|---:|
| POST /recall (profile=personal) | 44.54 | 60.47 | 41.99 | 55.76 |
| GET /episodes (q=단어) | 8.83 | 13.02 | 7.78 | 9.79 |
| GET /episodes (q=드문 글자) | 16.59 | 23.23 | **16.55** | 22.29 |
| GET /episodes (작은 계정, 50개) | 4.81 | 6.92 | 4.7 | 9.52 |

색인을 넣었는데도 드문 낱말 검색이 그대로였다 → 원인은 아래 2번.

## 찾은 것

1. **목록 검색(q)에 쓸 색인이 없었다.** `memory_episodes.body`에 pg_bigm GIN이 없어 `LIKE '%낱말%'`이 id 역순으로 표를 훑었다.
   같은 DB에서 `EXPLAIN ANALYZE`: 드문 낱말 17.1ms(색인 없음, 표 훑기) → 0.36ms(GIN 색인).
2. **준비된 문장의 일반 계획이 굳는다.** psycopg는 같은 SQL을 5번 넘게 보내면 서버에 준비(prepare)해 둔다. Postgres는 그 뒤 값과 상관없는
   일반 계획을 고를 수 있는데, 흔한 낱말에서는 "id 역순 훑기"가 싸서 그 계획으로 굳고, 드문 낱말에도 그대로 써서 표 전체를 훑었다.
   psql에서 직접 보낸 같은 질의(0.5ms)와 HTTP 측정(16.5ms)이 달랐던 이유. → 검색어가 있는 목록과 `/recall`은 트랜잭션 안에서
   `set local plan_cache_mode = force_custom_plan`. 드문 낱말 p50 16.6ms → 4.4ms.
3. **계정 전체 최신순 목록**은 `(account, id)` 색인이 없어 PK 역순 훑기 + 계정 거르기였다. 지금 데이터(큰 계정 80%)에서는 둘 다 1ms 아래라
   HTTP 숫자로는 차이가 거의 없다. 계정이 많아지고 작은 계정이 오래된 데이터만 가질 때를 위한 색인 (EXPLAIN: `Index Only Scan Backward using memory_episodes_account_id`).
4. **`/recall`은 DB가 대부분이다.** 60회 평균 쪼개기(p50): 임베딩 1.8ms, DB 36.0ms, 합계 38.9ms.
   - 벡터 후보 40개: HNSW(`vector_cosine_ops`, `ef_search=100`, `iterative_scan=relaxed_order`) 약 20ms.
   - 낱말 후보 40개: pg_bigm GIN `memory_chunks_bigm` + `bigm_similarity` 정렬 약 17ms.
   - 운영에서는 Voyage 임베딩·리랭커가 네트워크로 수백 ms라 DB 몫은 작다. `ef_search`는 검색 품질 값이라 그대로 둔다.
5. **`used` 표시 확인용 `(episode_id, outcome)` 색인은 넣지 않았다.** 넣어 봤지만 Postgres가 `NOT EXISTS`를 해시 하위 계획(표시 표 한 번 훑기, 약 0.7ms)으로
   풀어 쓰이지 않았다. 쓰이지 않는 색인은 쓰기만 느리게 한다.

## 0002에 넣은 것

| 색인 | 쓰는 곳 |
|---|---|
| `memory_episodes (account, id)` | `GET /episodes` 계정 전체 최신순·키셋 |
| `memory_episodes USING gin (body gin_bigm_ops)` | `GET /episodes?q=` |
| `memory_jobs (locked_at) WHERE status = 'running'` | 작업자가 임대 끝난 작업 다시 가져가기 (끝난 작업이 쌓여도 작게 유지) |

그대로 둔 것 (이미 맞음): `memory_chunks` HNSW `vector_cosine_ops`(질의가 `<=>`), `memory_chunks` pg_bigm GIN, `memory_episodes (account, profile, id)`,
`memory_jobs (run_after) WHERE status='queued'`, `memory_briefs (account, kind, version)` 유일.

## 검색 품질 (2026-12-21, 운영 데이터)

`scripts/search_eval.py`로 잰다. 정답 페이지를 정해 둔 질문 58개(짧은 낱말 15, 한국어 문장 15, 영어 5, 섞임 3,
표현을 바꾼 어려운 질문 20). 질문 모음은 개인 기억 제목이 들어가서 저장소 밖(`~/.config/folio-memory/search-golden.json`)에 둔다.

| 방식 | 1등 맞힘 | 3등 안 | MRR | p50 |
|---|---|---|---|---|
| 재정렬 켬 (기본) | 57/58 | 58/58 | 0.989 | 784ms |
| 재정렬 끔 | 47/58 | 57/58 | 0.890 | 445ms |

이 숫자로 정한 것 (vault-intelligence 구조와 비교한 뒤):
- **짧은 낱말 질문도 재정렬한다.** "짧은 질문은 재정렬이 해친다"는 다른 저장소의 관찰이 여기서는 반대였다 (짧은 낱말 14/15 vs 13/15).
- **질문 늘리기(동의어·가상 문서)는 넣지 않는다.** 표현을 바꾼 어려운 질문 20개, 영어·섞임 질문이 이미 전부 1등이라 늘릴 여지가 없고,
  넣으면 LLM 호출만큼 느려진다. 질문 모음에서 못 맞히는 갈래가 생기면 다시 본다.
- 점수를 그대로 더하지 않고 등수로 합친다(RRF). 벡터 점수와 낱말 점수는 범위가 달라 가중합이면 한쪽이 묻힌다.
- 관련 기억(`POST /related`, MCP `memory_related`)은 기준 기억 조각들의 평균 벡터로 HNSW 이웃을 찾는다. 바깥 모델을 부르지 않는다.

## 아직 안 한 것

- `/recall`의 벡터·낱말 두 질의를 연결 두 개로 동시에 보내면 DB 몫이 약 20ms로 줄 수 있다 (미측정, 코드 구조가 바뀌어 이번에는 안 함).
- 추출 예약(`extract.enqueue_due`, 60초마다)은 `memory_raw_lines` 전체를 세션별로 묶는다. 원문 줄이 수백만이 되면 다시 볼 것 (이번 측정에 원문 줄 없음).
