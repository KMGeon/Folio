#!/usr/bin/env bash
# OmniMemEval LoCoMo 를 한 기억 시스템에 돌린다. 답변·채점·mem0 추출은 Claude(claude-haiku-5-5), 키는 bench/.env 에서 읽는다.
#   bench/scripts/run_locomo.sh <folio|mem0oss|hindsight> <version> [run_locomo_eval.sh 옵션...]
#   LOCOMO_DATA=data/locomo/locomo_pilot1.json bench/scripts/run_locomo.sh folio pilot1 --to-step 1
# 채점 도구 폴더는 ~/OmniMemEval. 다른 곳에 받았으면 OMNIMEMEVAL_DIR 로 바꾼다.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OMNI="${OMNIMEMEVAL_DIR:-$HOME/OmniMemEval}"
[[ -d "$OMNI" ]] || { echo "채점 도구 폴더가 없습니다: $OMNI (받은 곳을 OMNIMEMEVAL_DIR 로 정해 주세요)"; exit 1; }
LIB="$1"; VERSION="$2"; shift 2
ENV_FILE="$ROOT/bench/omnimemeval/env/.env.$LIB${VARIANT:+-$VARIANT}"
[[ -f "$ENV_FILE" ]] || { echo "no env file: $ENV_FILE"; exit 1; }
if [[ "$LIB" == folio ]]; then set -a; source "$ROOT/bench/.state/folio.env"; set +a; fi
cd "$OMNI"
source .venv/bin/activate
set -a; source "$ROOT/bench/.env"; set +a
exec sh -c '
  export ANSWER_API_KEY="$ANTHROPIC_API_KEY" EVAL_API_KEY="$ANTHROPIC_API_KEY"
  lib="$0" env="$1" ver="$2"; shift 2
  exec ./scripts/run_locomo_eval.sh --lib "$lib" --env "$env" --version "$ver" --workers 2 "$@"' "$LIB" "$ENV_FILE" "$VERSION" "$@"
