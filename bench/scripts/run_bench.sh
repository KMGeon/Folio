#!/usr/bin/env bash
# OmniMemEval 의 시험 하나를 한 기억 시스템에 돌린다. 답변·채점·mem0 추출은 Claude(claude-haiku-5-5), 키는 bench/.env 에서 읽는다.
#   bench/scripts/run_bench.sh <locomo|lme|beam> <folio|mem0oss|hindsight> <version> [run_<시험>_eval.sh 옵션...]
#   bench/scripts/run_bench.sh lme folio v0230
#   bench/scripts/run_bench.sh beam folio v0230-1m --scale 1m      # BEAM 은 크기마다 version 을 다르게 준다
#   LOCOMO_DATA=… · LME_DATA=… 로 시험지를 잘라 둔 파일로 바꿀 수 있다
# 채점 도구 폴더는 ~/OmniMemEval. 다른 곳에 받았으면 OMNIMEMEVAL_DIR 로 바꾼다.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OMNI="${OMNIMEMEVAL_DIR:-$HOME/OmniMemEval}"
[[ -d "$OMNI" ]] || { echo "채점 도구 폴더가 없습니다: $OMNI (받은 곳을 OMNIMEMEVAL_DIR 로 정해 주세요)"; exit 1; }
BENCH="$1"; LIB="$2"; VERSION="$3"; shift 3
[[ -f "$OMNI/scripts/run_${BENCH}_eval.sh" ]] || { echo "모르는 시험: $BENCH (locomo · lme · beam)"; exit 1; }
ENV_FILE="$ROOT/bench/omnimemeval/env/.env.$LIB${VARIANT:+-$VARIANT}"
[[ -f "$ENV_FILE" ]] || { echo "no env file: $ENV_FILE"; exit 1; }
if [[ "$LIB" == folio ]]; then
  URL="${FOLIO_BENCH_URL:-}"  # 다른 포트에 띄운 서버(고친 코드)로 같은 자료를 읽을 때 준다
  set -a; source "$ROOT/bench/.state/folio.env"; FOLIO_BENCH_URL="${URL:-$FOLIO_BENCH_URL}"; set +a
fi
cd "$OMNI"
source .venv/bin/activate
set -a; source "$ROOT/bench/.env"; set +a
exec sh -c '
  export ANSWER_API_KEY="$ANTHROPIC_API_KEY" EVAL_API_KEY="$ANTHROPIC_API_KEY"
  bench="$0" lib="$1" env="$2" ver="$3"; shift 3
  exec "./scripts/run_${bench}_eval.sh" --lib "$lib" --env "$env" --version "$ver" --workers "${WORKERS:-2}" "$@"' "$BENCH" "$LIB" "$ENV_FILE" "$VERSION" "$@"
