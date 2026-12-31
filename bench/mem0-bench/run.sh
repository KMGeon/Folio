#!/usr/bin/env bash
# mem0 의 측정 도구를 이 컴퓨터의 Folio 에 돌린다. 지시문·채점 기준·계산·top_k(200)는 mem0 것 그대로고, 답변·채점 모델만 바꾼다.
# 생각 강도는 mem0 처럼 보내지 않는다. 모델 기본값으로 돈다 (DeepSeek 은 high).
#   bench/mem0-bench/run.sh <locomo|longmemeval|beam-1m|beam-10m> <이름> [도구 옵션...]
# 같은 이름으로 다시 부르면 끝난 문항은 건너뛰고 이어서 한다.
# 끝에 --rerun-cut 을 붙이면, 답이 토큰 제한(4,096)에서 잘린 문항만 제한 16,000 으로 다시 풀어 <이름>-long 에 남긴다.
#   OPENGATEWAY_API_KEY   꼭 필요. bench/.env 에 적거나 환경 변수로 준다
#   MEM0_BENCH_MODEL      기본 deepseek/deepseek-v4.1-flash-eco
#   MEM0_BENCH_DIR        측정 도구 폴더 (기본 ~/memory-benchmarks, setup.sh 가 받는다)
#   FOLIO_BENCH_ENV       Folio 서버 접속 정보 (기본 bench/.state/folio.env, folio_up.sh 가 만든다)
#   WORKERS               한꺼번에 푸는 문항 수 (기본 8)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DIR="${MEM0_BENCH_DIR:-$HOME/memory-benchmarks}"
MODEL="${MEM0_BENCH_MODEL:-deepseek/deepseek-v4.1-flash-eco}"
[[ -d "$DIR/.venv" ]] || { echo "측정 도구가 없습니다. 먼저 bench/mem0-bench/setup.sh 를 돌려 주세요 ($DIR)"; exit 1; }
BENCH="${1:?시험 이름}"; NAME="${2:?결과 이름}"; shift 2
case "$BENCH" in
  locomo) OPTS=(--resume) ;;
  longmemeval) OPTS=(--all-questions) ;;
  beam-1m) OPTS=(--resume --chat-sizes 1M) ;;
  beam-10m) OPTS=(--resume --chat-sizes 10M) ;;
  *) echo "모르는 시험: $BENCH (locomo · longmemeval · beam-1m · beam-10m)"; exit 1 ;;
esac
KEY="${OPENGATEWAY_API_KEY:-}"
set -a; [[ -f "$ROOT/bench/.env" ]] && source "$ROOT/bench/.env"; source "${FOLIO_BENCH_ENV:-$ROOT/bench/.state/folio.env}"; set +a
export OPENAI_API_KEY="${KEY:-${OPENGATEWAY_API_KEY:?OPENGATEWAY_API_KEY 가 없습니다}}" OPENAI_BASE_URL=https://apis.opengateway.ai/v1
# BEAM 의 날짜는 도구가 이 컴퓨터 시간대로 읽는다. UTC 로 고정하지 않으면 한국에서는 하루 앞당겨진다
export TZ=UTC
cd "$DIR"
mkdir -p logs
# 부를 때마다 토큰 수와 끝난 이유를 한 줄씩 남긴다. 생각이 길어 답이 잘린 횟수를 센다
export BENCH_USAGE_LOG="$DIR/logs/$NAME-usage.jsonl"
if [[ "${1:-}" == --rerun-cut ]]; then
  export BENCH_MAX_TOKENS=16000 BENCH_USAGE_LOG="$DIR/logs/$NAME-long-usage.jsonl" PYTHONPATH="$DIR"
  exec .venv/bin/python "$ROOT/bench/mem0-bench/rerun_cut.py" "${BENCH%%-*}" "$NAME" "$MODEL"
fi
exec .venv/bin/python -m "benchmarks.${BENCH%%-*}.run" --project-name "$NAME" --run-id "$NAME" --backend folio \
  --provider openai --answerer-model "$MODEL" --judge-model "$MODEL" \
  --top-k 200 --top-k-cutoffs 200 --max-workers "${WORKERS:-8}" "${OPTS[@]}" "$@"
