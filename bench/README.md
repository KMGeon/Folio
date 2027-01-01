# 공개 벤치마크: Folio · mem0 · Hindsight (LoCoMo)

> Folio 0.13.0 은 2026-12-28, mem0 · Hindsight 는 2026-12-21 측정. 숫자는 모두 시험한 노트북에서 실제로 돌린 결과다.
> 공개 채점 도구 [OmniMemEval](https://github.com/MemTensor/OmniMemEval)(커밋 `a396a2e`)의 LoCoMo 시험을 세 기억 시스템에 돌렸다. 질문, 답변 모델, 채점은 같고, 기억을 만들고 찾는 모델은 시스템마다 다르다 ([설정](SETTINGS.md)).

## 결과

<!-- RESULTS:BEGIN -->
LoCoMo 10개 대화, 질문 1,540개. 답변·채점 모두 `claude-haiku-5-5`. 높은 순. Folio 는 0.13.0(2026-12-28), mem0 · Hindsight 는 2026-12-21 결과다.

| 시스템 | 전체 | 한 번에 찾기(Single-Hop) | 여러 개 엮기(Multi-Hop) | 시간(Temporal) | 상식 섞기(Open-Domain) | 답변에 넣은 토큰 | 검색 p50(ms) | 검색 p95(ms) | 채점 문항 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hindsight (오픈소스) | 88.38 | 94.41 | 82.27 | 84.42 | 66.67 | 45,312 | 7,877 | 15,686 | 1,540 |
| Folio (드림+원문 근거) | 83.57 | 89.54 | 76.60 | 80.37 | 62.50 | 8,930 | 545 | 703 | 1,540 |
| Folio (원문 검색) | 80.58 | 87.28 | 67.73 | 79.13 | 64.58 | 8,137 | 553 | 704 | 1,540 |
| mem0 (오픈소스) | 60.97 | 76.22 | 64.89 | 19.31 | 55.21 | 2,885 | 162 | 229 | 1,540 |
| Folio (드림 페이지만) | 55.00 | 56.84 | 52.84 | 55.14 | 44.79 | 3,030 | 480 | 617 | 1,540 |

한 줄 요약:
- **Hindsight 가 가장 높다 (88.4)**. 대신 질문마다 4만 5천 토큰을 꺼내 준다 (Folio 의 5배). 검색도 8초 걸린다 (노트북에서 재정렬 모델을 직접 돌려서).
- **Folio 드림+원문 근거 83.6**: Hindsight 보다 4.8점 낮지만, 토큰은 1/5이고 검색은 0.5초다.
- **mem0 오픈소스판 61.0**: 시간 질문이 19%로 크게 약하다 (아래 "mem0 오픈소스판의 시간 처리").
- **Folio 드림 페이지만 55.0**: 매 질문 자동 검색 기본값이다. 지난번보다 18.4점 올랐지만, 세부 사실 질문은 여전히 원문을 같이 찾을 때보다 약하다.

### Folio 이전 버전과 비교

| 변형 | 2026-12-21 (`11535d8`) | 0.13.0 | 차이 | 새로 맞힘 / 새로 틀림 | 토큰 | 검색 p50(ms) |
|---|---:|---:|---:|---:|---:|---:|
| 드림+원문 근거 | 82.73 | 83.57 | +0.84 | 72 / 59 | 8,726 → 8,930 | 571 → 545 |
| 원문 검색 | 80.45 | 80.58 | +0.13 | 66 / 64 | 8,147 → 8,137 | 581 → 553 |
| 드림 페이지만 | 36.56 | **55.00** | **+18.44** | 398 / 114 | 2,573 → 3,030 | 488 → 480 |

- 앞의 두 변형은 흔들림 안이라 같다고 본다. 확실히 오른 것은 "드림 페이지만"이다.
- 0.13.0은 페이지에 들어간 노트로도 페이지를 찾고, 질문에 맞은 노트를 페이지마다 2개까지 근거(`evidence`)로 준다. 채점 도구의 연결부가 이 근거를 플러그인과 같은 줄 모양으로 답변 모델에 넘기게 고쳤다. 예전 서버는 근거를 주지 않으므로 2026-12-21 점수에는 영향이 없다.
- 드림도 함께 바뀌었고 드림 글은 돌릴 때마다 조금씩 다르다. 무엇이 몇 점을 올렸는지는 나눠 재지 않았다.

원 자료: `results/locomo-2026-12-28.json` (같은 이름 `.md` 는 위 표), 지난번은 `results/locomo-2026-12-21.json`.
<!-- RESULTS:END -->

### 긴 노트에서 조각을 여러 개 꺼낸 뒤 (2026-12-31)

Folio 0.23.0과, 거기에 긴 노트에서 맞는 조각을 여러 개 꺼내는 수정만 더한 코드를 같은 조건으로 견줬다. LongMemEval과 BEAM은 처음 쟀다. 답변·채점은 위와 같은 `claude-haiku-5-5`다.

| 시험 | 문항 | 고치기 전 | 고친 뒤 |
|---|---:|---:|---:|
| LongMemEval | 500 | 41.60 | **87.40** |
| LoCoMo (드림+원문 근거) | 1,540 | 82.14 | **88.96** |
| LoCoMo (원문 검색) | 1,540 | 80.00 | **88.31** |
| BEAM 1M | 700 | 63.93 | **67.33** |
| BEAM 10M | 200 | 48.72 | 49.13 |

갈래별 점수와 검색 시간은 `results/*-2026-12-31.md`에, 무엇을 고쳤는지는 [기억 서버 성능](../memory/docs/PERFORMANCE.md)에 있다. LoCoMo를 드림 페이지만으로 찾는 변형은 고치기 전 48.77로 0.13.0의 55.00보다 낮고, 까닭은 아직 모른다. 고친 뒤에는 재지 않았다.

### 네 시험 점수: Folio 와 mem0 (2027-01-01)

mem0 가 공개한 측정 도구의 문항·지시문·채점 기준을 그대로 썼다. Folio 는 답변·채점 모두 `deepseek/deepseek-v4.1-flash-eco`(생각 강도 medium), 임베딩은 Voyage `voyage-4-lite` 다.

| 시험 | 문항 | Folio 점수 | mem0 발표 점수 | Folio P50 | Folio P95 | mem0 발표 P50 |
|---|---:|---:|---:|---:|---:|---:|
| LoCoMo | 1,540 | 95.00 | 92.5 | 0.69초 | 1.08초 | 0.88초 |
| LongMemEval | 500 | 92.20 | 94.4 | 0.69초 | 1.08초 | 1.09초 |
| BEAM 1M | 700 | 63.46 | 64.1 | 0.95초 | 1.71초 | 1.00초 |
| BEAM 10M | 200 | 49.75 | 48.6 | 3.52초 | 8.83초 | 1.05초 |

- **mem0 칸은 [mem0 README](https://github.com/mem0ai/mem0#new-memory-algorithm-april-2026) 가 발표한 값이고, 우리가 잰 것이 아니다.** 유료 클라우드판이고 답변·채점 모델도 다르다(공개한 결과 파일에는 GPT-5, LongMemEval 은 적혀 있지 않음). 그래서 이 표로 누가 이겼다고 말할 수 없다.
- 검색 시간도 조건이 다르다. Folio 는 시험한 노트북에서 한 번에 하나씩 200문항을 물었고, mem0 는 자기 클라우드에서 잰 값이다. mem0 README 에는 P95 가 없다.
- **BEAM 10M 은 Folio 검색이 느리다.** 가운데 값이 3.52초, 느린 쪽 5%는 8.83초를 넘는다. 낱말을 찾는 데 가장 오래 걸린다 ([까닭](../memory/docs/PERFORMANCE.md)). 이 표는 그 일부를 고치기 전에 쟀다.
- Folio 점수는 2026-12-31 에 찾아 둔 기억으로 답변과 채점만 medium 으로 다시 한 것이다. 아래 2026-12-31 표는 생각 강도를 정하지 않은 값이라 조금 다르다.

#### 같은 모델로 직접 돌린 mem0 오픈소스판

모델 차이를 없애려고 mem0 오픈소스판 2.2.1 을 같은 노트북, 같은 DeepSeek, 같은 임베딩으로 돌렸다. 두 제품이 모두 푼 문항끼리만 견준다.

| 시험 | 견준 문항 | Folio 점수 | mem0 점수 | Folio P50 | mem0 P50 | Folio P95 | mem0 P95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| LoCoMo | 1,540 / 1,540 | 95.00 | 92.73 | 0.69초 | 0.47초 | 1.08초 | 0.66초 |
| LongMemEval | 367 / 500 | 89.92 | 91.55 | 0.69초 | 1.00초 | 1.08초 | 1.39초 |
| BEAM 1M | 489 / 700 | 64.20 | 62.50 | 0.95초 | 0.69초 | 1.71초 | 1.51초 |

답이 4,096토큰 제한에서 잘려 비면 0점이다. 그 영향을 빼고 보면 이렇다.

| 시험 | Folio 빈 답 | mem0 빈 답 | 둘 다 답한 문항 | Folio | mem0 | Folio 다시 풀면 | mem0 다시 풀면 |
|---|---:|---:|---:|---:|---:|---:|---:|
| LoCoMo | 19 | 32 | 1,501 | 96.40 | 94.80 | 95.97 | 94.22 |
| LongMemEval | 2 | 1 | 364 | 90.38 | 92.31 | - | - |
| BEAM 1M | 38 | 76 | 399 | 70.91 | 74.72 | - | - |

- **LoCoMo 는 Folio 가, LongMemEval 은 mem0 가 조금 높다.** BEAM 1M 은 전체로는 Folio 가 높지만, mem0 의 답이 두 배 많이 잘린 탓이다. 둘 다 답한 문항만 보면 mem0 가 3.8점 높다.
- **mem0 의 LongMemEval 과 BEAM 1M 은 끝까지 돌리지 않았다.** 모델 비용 때문에 367문항과 489문항에서 멈췄고 먼저 끝난 순서라 무작위로 고른 것이 아니다. LongMemEval 은 여섯 갈래 가운데 하나(`single-session-assistant`)가 빠졌고 `knowledge-update` 는 2문항뿐이다. BEAM 10M 은 돌리지 않았다.
- mem0 는 답할 때 읽는 토큰이 Folio 의 1.6~2.7배다.
- mem0 가 저장할 때 사실을 뽑은 호출 147,864번 가운데 150번은 32,000토큰에서 끊겼다.
- Folio 는 속도를 잴 때 몇 번(LongMemEval 2번, BEAM 1M 6번, BEAM 10M 3번) 재정렬을 건너뛰었다. 그 시간도 그대로 넣었다.
- 한 번씩만 돌렸다. 1~2점 차이는 흔들림으로 본다.

P90, 토큰, 갈래별 점수는 [`results/compare-2027-01-01.md`](results/compare-2027-01-01.md)에, 조건과 다시 돌리는 법은 [`mem0-bench/README.md`](mem0-bench/README.md)에 있다.

### mem0 의 측정 도구로 잰 점수 (2026-12-31)

mem0 가 공개한 도구를 지시문과 채점 기준까지 그대로 쓰고 모델만 `deepseek/deepseek-v4.1-flash-eco`로 바꿨다. 위의 점수와는 조건이 달라 섞어 비교하지 않는다.

| 시험 | 문항 | Folio | 잘린 답 | 잘린 답을 다시 풀면 | mem0 발표 (GPT-5, 유료 클라우드) |
|---|---:|---:|---:|---:|---:|
| LoCoMo | 1,540 | **95.32** | 14 | 95.91 | 92.5 |
| LongMemEval | 500 | 91.80 | 2 | 91.80 | **94.4** |
| BEAM 1M | 700 | 63.99 | 89 | 67.98 | 64.1 |
| BEAM 10M | 200 | 48.42 | 35 | 52.71 | 48.6 |

- **모델이 달라서 누가 이겼다고 말할 수 없다.** 답변도 채점도 DeepSeek 가 했고, GPT-5 보다 후하거나 박하게 채점하는지는 재지 않았다. mem0 결과 파일에는 LoCoMo 와 BEAM 의 모델이 GPT-5 로 적혀 있고, LongMemEval 은 적혀 있지 않다.
- 도구가 답에 주는 4,096토큰에는 생각도 들어간다. DeepSeek 가 생각하다 다 써서 끝내지 못한 답을 "잘린 답"으로 셌다 (LongMemEval 과 BEAM 10M 은 잘린 채점이 1번씩 들어 있다). 그 문항만 16,000토큰으로 다시 푼 점수를 옆에 적었다.
- 다른 조건과 다시 돌리는 법은 [`mem0-bench/README.md`](mem0-bench/README.md)에 있다.

### 표의 칸

- **전체** = 채점관이 "맞음"이라고 본 비율 (%). 질문 1,540개 (LoCoMo 10개 대화, 함정 질문 5번 갈래는 원 도구 규칙대로 뺌).
- **답변에 넣은 토큰** = 질문 하나에 답변 모델이 읽은 입력 토큰 평균 (Claude 토큰 셈). 기억 시스템이 꺼내 준 글의 양이다. 적을수록 싸고 빠르다.
- **검색 p50/p95** = 기억 시스템에서 기억을 꺼내는 데 걸린 시간 (시험한 노트북, 다른 작업과 같이 돈 상태).

### 이 표를 읽을 때

| 주의할 점 | 내용 |
|---|---|
| 공개 표와 직접 비교 금지 | 원 저장소의 공개 표는 답변 `gpt-4.1-mini` · 채점 `gpt-4o-mini`. 여기서는 셋 다 `claude-haiku-5-5`(effort low)로 답하고 채점했다. 같은 표 안에서만 비교한다. |
| mem0 · Hindsight 는 오픈소스판 | 둘 다 시험한 노트북에서 오픈소스판을 돌렸다. 공개 표의 mem0 · Hindsight 는 클라우드판이다. |
| 기억을 쓰는 모델이 다르다 | Folio 드림 `claude-sonnet-5-5`, mem0 추출 `claude-haiku-5-5`, Hindsight 추출 `gpt-4.1-mini`. 원 저장소 공개 표도 이런 차이를 허용하고 밝히게 한다. |
| mem0 오픈소스판의 시간 처리 | mem0 오픈소스판은 대화 시각을 따로 받는 칸(`timestamp`)이 클라우드 전용이라, 원 도구 방식대로 `[시각] 내용` 으로 글에 넣었다. "어제" 같은 말을 넣은 날 기준으로 풀어 버리는 일이 있어 시간 질문에 불리하다. |
| 한 번만 돌림 | 같은 설정으로 여러 번 돌린 평균이 아니다. 대화 1개(질문 152개) 맛보기와 전체 점수 차이가 5~10점 났으니, 1~2점 차이는 흔들림 안이라고 본다. |

### Folio 변형 셋

Folio 는 한 번 넣고 세 가지로 찾았다.

| 변형 | 찾는 대상 | 운영에서 |
|---|---|---|
| 원문 검색 | 대화 회차마다 하나씩 넣은 노트 조각 (드림 전) | 드림이 아직 안 읽은 노트 |
| 드림 페이지만 | 드림이 만든 주제 페이지(근거 노트 2개까지 붙음) + 드림이 안 읽은 노트 | 매 질문 자동 검색(`/recall`) 기본값 |
| 드림 + 원문 근거 | 주제 페이지 + 드림이 이미 읽은 노트까지 | MCP `memory_search(include_evidence=true)` |

드림은 대화 10개(원문 약 87만 자)를 인물·주제 페이지 21장(평균 약 1,200자)으로 정리했다. 약 35배 압축이고, 영어 대화를 한국어 페이지로 적는다.
그래서 "드림 페이지만"은 근거 노트가 붙어도 세부 사실(날짜·물건 이름)을 잃는다. 원문 근거를 같이 찾으면 원문 검색보다 높다 = 페이지가 원문 위에서는 도움이 된다.

## 다시 돌리기

```text
 내 컴퓨터
 ┌──────────────────────────────────────────────────────────────────────┐
 │ ~/OmniMemEval  (채점 도구 + bench/omnimemeval/omnimemeval.patch)     │
 │   ├─ folio      → http://127.0.0.1:8891  (bench/scripts/folio_up.sh)   │
 │   │               임시 Postgres 컨테이너 fm-locomo-pg:5544              │
 │   ├─ mem0oss    → mem0ai 라이브러리 (같은 컨테이너의 mem0 DB, pgvector)  │
 │   └─ hindsight  → http://127.0.0.1:8888  (bench/scripts/hindsight_up.sh)│
 │ 답변·채점: Claude API (claude-haiku-5-5), 키는 bench/.env             │
 └──────────────────────────────────────────────────────────────────────┘
```

1. 채점 도구 받기 (다른 폴더에 받으면 `export OMNIMEMEVAL_DIR=<받은 폴더>`로 알려 준다)
   ```bash
   git clone https://github.com/MemTensor/OmniMemEval ~/OmniMemEval
   cd ~/OmniMemEval && git checkout a396a2e
   git apply <Folio>/bench/omnimemeval/omnimemeval.patch
   uv venv -p 3.12 .venv
   uv pip install -p .venv -r requirements_user_memory.txt "mem0ai[nlp]" "psycopg[binary,pool]" fastembed anthropic
   uv pip install -p .venv "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
   .venv/bin/python data/locomo/prepare_locomo.py
   ```
2. 키 넣기: `bench/.env`에 `VOYAGE_API_KEY=`, `ANTHROPIC_API_KEY=`, `OPENAI_API_KEY=` 세 줄을 적는다 (git에 올라가지 않음)
3. 기억 시스템 띄우기 (Folio 저장소 뿌리에서)
   ```bash
   bench/scripts/folio_up.sh
   docker exec fm-locomo-pg psql -U postgres -c "create database mem0" -c "\c mem0" -c "create extension vector"
   bench/scripts/hindsight_up.sh          # OpenAI 키 필요
   ```
4. 돌리기 (`V` 는 아무 이름)
   ```bash
   bench/scripts/run_locomo.sh mem0oss  $V
   bench/scripts/run_locomo.sh hindsight $V
   # Folio: 넣기 → 원문 채점 → 드림 → 드림 뒤 두 변형 (원문 채점이 드림 전에 끝나야 한다)
   bench/scripts/run_locomo.sh folio $V --to-step 1
   bench/scripts/run_locomo.sh folio $V --from-step 2
   uv run --project memory --env-file bench/.env python bench/scripts/folio_dream_all.py --rounds 12
   FOLIO_PROFILE_VERSION=$V bench/scripts/run_locomo.sh folio $V-dream --from-step 2
   FOLIO_PROFILE_VERSION=$V VARIANT=evidence bench/scripts/run_locomo.sh folio $V-dreamev --from-step 2
   ```
   LongMemEval 과 BEAM 은 `bench/scripts/run_bench.sh lme folio $V`, `bench/scripts/run_bench.sh beam folio $V-1m --scale 1m` 으로 돌린다. DB 가 수십 GB 가 되므로 `folio_up.sh` 에 `FOLIO_BENCH_PGDATA=<빈 폴더>` 를 준다.
   대화 1개로 먼저 보려면 앞에 `LOCOMO_DATA=data/locomo/locomo_pilot1.json` 을 붙인다 (첫 대화만 잘라 둔 파일).
5. 표 만들기
   ```bash
   python3 bench/scripts/summarize.py --out bench/results/locomo-$V \
     "Folio (드림+원문 근거)=folio-$V-dreamev" "Folio (원문 검색)=folio-$V" "Folio (드림 페이지만)=folio-$V-dream" \
     "Hindsight=hindsight-$V" "mem0=mem0oss-$V"
   ```
6. 끄기: `bench/scripts/folio_up.sh down`, `bench/scripts/hindsight_up.sh down`

## 채점 도구에 고친 것 (`omnimemeval/omnimemeval.patch`)

| 파일 | 고친 것 |
|---|---|
| `client_factory/folio_client.py` (새) | Folio 연결부. 대화 하나 = Folio 프로필 하나, 회차 하나 = `note` 에피소드 하나(두 사람 말 + 시각 + 사진 설명). 찾기는 `POST /api/memory/recall` top 20, 재정렬 켬. 페이지에 붙어 온 근거 노트도 답변 모델에 넘긴다 |
| `client_factory/mem0oss_client.py` (새) | mem0 오픈소스 라이브러리 연결부. 넣기·찾기 방식은 원 도구의 mem0(클라우드) 연결부를 따름 |
| `utils/llm_client.py` | `ANSWER_PROVIDER=anthropic` 이면 답변·채점을 Claude 공식 SDK(Messages API)로 보냄. `temperature` 는 뺌(지금 Claude 는 안 받음) |
| `utils/nlp_metrics.py` | 채점관 답에서 `"label": "CORRECT"` 를 찾는 규칙을 넓힘. Claude 는 `{"reasoning": ..., "label": ...}` 이나 코드 블록으로 답할 때가 있어 원래 규칙(`{"label": ...}` 만)으로는 19%를 못 읽었다. 모든 시스템에 똑같이 적용 |
| `locomo/*.py`, `client_factory/registry.py`, `utils/search_helpers.py` | 두 연결부 등록, `LOCOMO_DATA` 로 시험지 파일 바꾸기 |
