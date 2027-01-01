# mem0-bench

mem0 가 공개한 측정 도구([mem0ai/memory-benchmarks](https://github.com/mem0ai/memory-benchmarks), 커밋 `4b61c5d`)를 Folio 에 그대로 돌린다.
시험은 LoCoMo · LongMemEval · BEAM 1M · BEAM 10M 네 가지다.

`bench/scripts` 의 측정(OmniMemEval)과는 지시문과 채점 기준이 달라서 두 점수를 섞어 비교하지 않는다.

## 돌리는 법

1. Folio 서버를 띄운다: `bench/scripts/folio_up.sh`
2. 도구를 받는다: `bench/mem0-bench/setup.sh`
3. `OPENGATEWAY_API_KEY` 를 `bench/.env` 에 적거나 환경 변수로 준다.
4. 시험을 돌린다. 멈추면 같은 명령으로 이어서 한다.

```bash
bench/mem0-bench/run.sh locomo my-locomo
bench/mem0-bench/run.sh longmemeval my-lme
bench/mem0-bench/run.sh beam-1m my-beam-1m
bench/mem0-bench/run.sh beam-10m my-beam-10m
```

5. 답이 토큰 제한에서 잘린 문항만 다시 푼다: `bench/mem0-bench/run.sh locomo my-locomo --rerun-cut`
6. 표를 만든다: `python3 bench/mem0-bench/summary.py --out bench/results/<이름> locomo=my-locomo ...`

BEAM 시험지는 도구가 Hugging Face 에서 받는다.

## mem0 가 잰 조건과 같은 것, 다른 것

| 항목 | mem0 발표 | 여기 |
|---|---|---|
| 시험지, 문항 수, 지시문, 채점 기준, 점수 계산 | - | 같다 |
| 답의 토큰 제한 | 4,096 | 같다. 잘린 문항을 16,000 으로 다시 푼 점수는 따로 적는다 |
| 답변·채점 모델 | GPT-5 (LongMemEval 결과 파일에는 적혀 있지 않다) | `deepseek/deepseek-v4.1-flash-eco` (`MEM0_BENCH_MODEL` 로 바꾼다) |
| 생각 강도 | 보내지 않음 (모델 기본값) | 보내지 않음 (DeepSeek 기본값은 high) |
| 질문마다 꺼내는 기억 | 200개까지 | 도구는 200개를 달라고 하지만 Folio 는 20개까지만 준다 |
| 저장 단위 | 말 한두 개씩 | 대화 한 번을 노트 하나로 (18,000자가 넘으면 나눔) |
| 제품 | mem0 유료 클라우드 | 자기 컴퓨터에서 도는 Folio |

모델이 다르므로 점수 차이가 모두 기억 제품의 차이는 아니다.

## 도구에서 고친 것 (`memory-benchmarks.patch`)

- `--backend folio` 를 더했다.
- BEAM 문항을 여러 개 동시에 푼다. 원래는 하나씩 푼다.
- 모델을 부를 때마다 토큰 수와 끝난 이유를 `logs/<이름>-usage.jsonl` 에 남긴다. `BENCH_MAX_TOKENS` 로 답의 제한을 바꿀 수 있다.

`run.sh` 는 시간대를 UTC 로 고정한다. BEAM 의 날짜를 도구가 컴퓨터 시간대로 읽어서, 한국에서는 하루 앞당겨지기 때문이다.
Folio 가 재정렬을 건너뛴 검색(재정렬 회사가 늦을 때)은 3번까지 다시 한다. 그래도 안 되면 로그에 `NO_RERANK` 가 남는다.

## Folio 와 mem0 오픈소스판을 나란히 재기

mem0 발표 점수는 답변·채점 모델이 달라 직접 비교할 수 없다. 그래서 두 제품을 같은 컴퓨터에서 같은 모델로 돌린다.

```mermaid
flowchart LR
  T[mem0 측정 도구] --> F[Folio 서버]
  T --> M[mem0 오픈소스판 서버<br/>+ Qdrant]
  T -- 답변 · 채점 --> P[중계기 proxy.py]
  M -- 기억 추출 · 임베딩 --> P
  P --> D[DeepSeek · Voyage]
```

```bash
export OPENGATEWAY_API_KEY=... VOYAGE_API_KEY=...
bench/scripts/folio_up.sh                                         # Folio
bench/mem0-bench/compare.sh up                                    # 중계기 · Qdrant · mem0
bench/mem0-bench/compare.sh mem0-oss locomo md-mem0-oss-locomo    # 저장하고 풀고 채점한다
bench/mem0-bench/compare.sh recut mem0-oss locomo md-mem0-oss-locomo
bench/mem0-bench/compare.sh latency mem0-oss locomo md-mem0-oss-locomo md-folio-locomo   # 다른 작업이 모두 끝난 뒤
# folio 와 다른 시험도 같은 방법으로 돌린 다음
MEM0_BENCH_DIR=~/memory-benchmarks python3 bench/mem0-bench/compare.py \
  --out bench/results/compare-<날짜> --latency bench/.state/mem0-oss/latency md
bench/mem0-bench/compare.sh down
```

| 항목 | Folio | mem0 오픈소스판 2.2.1 |
|---|---|---|
| 답변·채점 | `deepseek/deepseek-v4.1-flash-eco`, 생각 강도 medium | 같다 |
| 임베딩 | Voyage `voyage-4-lite`, 1,024차원 | 같다 |
| 저장할 때 쓰는 AI | 없음. 대화 원문을 노트로 넣고, 추출과 드림은 하지 않는다 | 위와 같은 DeepSeek 로 사실을 뽑는다 |
| 검색 | 뜻 + 낱말, Voyage `rerank-3-lite` 재정렬 | 뜻 + 낱말 + 이름 연결. 재정렬은 없다 (기본값) |
| 저장소 | PostgreSQL | Qdrant |
| 꺼내는 기억 | 20개까지 (원문 조각) | 200개까지 (한 줄 사실) |

- mem0 오픈소스판의 `add()` 는 대화한 날짜를 받지 않는다. 그대로 두면 날짜를 묻는 문항을 거의 못 푼다. 그래서 추출 지시문에 대화한 날짜를 알려 주고 기억마다 날짜를 붙였다 (`mem0_server.py`). mem0 에 유리하게 맞춘 것이다.
- 검색 시간은 다른 작업을 모두 멈추고 한 번에 하나씩, 시험마다 같은 200문항으로 잰다. Folio 도 재정렬이 늦었을 때 다시 묻지 않고 한 번만 묻는다.
- `compare.py` 는 표를 두 가지 만든다. 하나는 Folio 의 네 시험 점수와 mem0 발표 점수, 다른 하나는 두 제품이 모두 푼 같은 문항끼리의 비교다. 한쪽이 덜 풀었으면 몇 문항인지 표에 나온다.
- DeepSeek 문서에는 medium 을 high 로 처리한다고 적혀 있다.
