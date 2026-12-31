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
