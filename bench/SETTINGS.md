# LoCoMo 측정 설정 (Folio 2026-12-28, mem0 · Hindsight 2026-12-21)

결과는 [`README.md`](README.md)에 있다.

![LoCoMo 벤치마크 측정 흐름](../docs/assets/benchmark-locomo-flow.png)

그림 원본은 [`docs/assets/benchmark-locomo-flow.drawio`](../docs/assets/benchmark-locomo-flow.drawio) (draw.io)이다. 저장소 README의 막대그림은 저장소 뿌리에서 이렇게 다시 만든다:

```bash
uv run --with matplotlib python bench/scripts/chart.py bench/results/locomo-2026-12-28.json docs/assets/benchmark-locomo.png
```

영어 · 일본어 · 중국어판은 뒤에 말을 붙인다. 예: `… docs/assets/benchmark-locomo.en.png en` (`en`, `ja`, `zh-CN`)

## 공통 (세 시스템 모두 같음)

| 항목 | 값 |
|---|---|
| 채점 도구 | [OmniMemEval](https://github.com/MemTensor/OmniMemEval) 커밋 `a396a2e` + 우리 패치 [`bench/omnimemeval/omnimemeval.patch`](omnimemeval/omnimemeval.patch) |
| 시험지 | LoCoMo `locomo10.json`: 대화 10개, 회차 272개, 채점 질문 1,540개 (함정 질문 갈래는 원 도구 규칙대로 뺌) |
| 찾기 | 질문마다 기억 **20개** (top-k 20) |
| 답변 | `claude-haiku-5-5`, effort `low`, 원 도구의 답변 지시문 그대로 |
| 채점 | `claude-haiku-5-5`, effort `low`, 원 도구의 채점 지시문 그대로, 질문당 1번 |
| 동시 호출 | 기억 시스템 2개씩, 답변·채점 10개씩 (Hindsight 답변만 분당 토큰 한도 때문에 4개) |
| 기계 | Apple M3 Pro 노트북 (메모리 36GB), 세 시스템 모두 이 노트북의 Docker·Python에서 실행 |

## 시스템별

| | Folio | mem0 | Hindsight |
|---|---|---|---|
| 판 | 이 저장소 `memory/` 0.13.0 (커밋 `32c9884`. 2026-12-21 결과는 `11535d8`) | `mem0ai` 2.2.1 (오픈소스 라이브러리) | Docker `hindsight` 1.3.3 (오픈소스 서버) |
| 저장소 | PostgreSQL 17 + pgvector + pg_bigm (임시 컨테이너) | 같은 컨테이너의 별도 DB, pgvector | 이미지 안의 내장 Postgres |
| 넣는 단위 | 대화 1개 = 프로필 1개, 회차 1개 = 노트 1개 (두 사람 말 + 회차 시각 + 사진 설명), 1,200자 조각으로 나눔 | 사람마다 따로, 메시지 20개씩, `[시각] 내용` | 대화 1개 = 기억 은행 1개, 회차 원문(JSON) + 시각 |
| 기억 정리 모델 | 드림 `claude-sonnet-5-5` | 사실 뽑기 `claude-haiku-5-5` | 사실 뽑기 `gpt-4.1-mini` |
| 임베딩 | `voyage-4-lite` | `BAAI/bge-small-en-v1.5` (노트북에서 직접) | `BAAI/bge-small-en-v1.5` (노트북에서 직접) |
| 찾기 | 뜻 검색 + 글자 검색(가중치 0.5) → 후보 30개를 `rerank-3-lite`로 재정렬 | 뜻 검색 + 키워드 + 개체 연결, 최소 점수 0 | recall 예산 `high`, 사실 32,768토큰 + 원문 조각 16,384토큰까지, 재정렬 `hs-rerank-1` (노트북에서 직접) |
| 그 밖 | 드림은 넣기 다음에 대화마다 한 번 (`bench/scripts/folio_dream_all.py`) | 사용자 지시문 끔 (원 도구 예시 설정과 같음), 원격 통계 끔 | 넣기를 동기로 (추출이 끝난 뒤 찾기) |
