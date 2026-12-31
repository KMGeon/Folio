#!/usr/bin/env bash
# LoCoMo 만 돌리는 짧은 이름: run_locomo.sh <folio|mem0oss|hindsight> <version> [옵션...]  (자세한 것은 run_bench.sh)
exec "$(dirname "$0")/run_bench.sh" locomo "$@"
