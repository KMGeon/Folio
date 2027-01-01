#!/usr/bin/env bash
# Folio 와 mem0 오픈소스판을 같은 모델(DeepSeek)·같은 임베딩(Voyage)으로 돌린다. 모든 AI 호출은 중계기(proxy.py)를 지난다.
#   bench/mem0-bench/compare.sh up                                   # 중계기 · Qdrant · mem0 서버를 띄운다
#   bench/mem0-bench/compare.sh <folio|mem0-oss> <locomo|longmemeval|beam-1m|beam-10m> <이름> [도구 옵션...]
#   bench/mem0-bench/compare.sh recut <folio|mem0-oss> <시험> <이름>    # 답이 잘린 문항만 제한 16,000 으로 다시 푼다 (<이름>-long)
#   bench/mem0-bench/compare.sh latency <folio|mem0-oss> <시험> <이름> [견줄 이름]  # 다른 작업이 없을 때, 견줄 쪽도 푼 문항으로 검색 시간을 잰다
#   bench/mem0-bench/compare.sh down                                 # 끈다. 자료는 bench/.state/mem0-oss 에 남는다
# 같은 이름으로 다시 부르면 이어서 한다.
#   OPENGATEWAY_API_KEY, VOYAGE_API_KEY   up 할 때 꼭 필요. 중계기만 갖는다
#   BENCH_EFFORT  생각 강도 (기본 medium)     WORKERS  한꺼번에 푸는 문항 수 (기본 10)
# 이름을 md-<제품>-<locomo|lme|beam-1m|beam-10m> 으로 지으면 compare.py 가 표로 만든다.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../.." && pwd)"
DIR="${MEM0_BENCH_DIR:-$HOME/memory-benchmarks}"; STATE="$ROOT/bench/.state/mem0-oss"
PROXY="${BENCH_PROXY_PORT:-9100}"; PORT="${MEM0_OSS_PORT:-8895}"
mkdir -p "$STATE"/{journal,latency}

wait_for() { for _ in $(seq 60); do curl -sf "$1" >/dev/null && return 0; sleep 2; done; echo "뜨지 않았습니다: $1 (기록: $STATE)"; return 1; }

case "${1:?up · down · latency · folio · mem0-oss}" in
  up)
    [[ -d "$STATE/venv" ]] || { uv venv -q -p 3.12 "$STATE/venv"
      uv pip install -q -p "$STATE/venv" "mem0ai[nlp]==2.2.1" fastembed qdrant-client fastapi uvicorn \
        "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"; }
    docker start bench-qdrant >/dev/null 2>&1 ||
      docker run -d --name bench-qdrant -v "$STATE/qdrant:/qdrant/storage" -p 127.0.0.1:6343:6333 qdrant/qdrant:latest >/dev/null
    wait_for http://127.0.0.1:6343/healthz
    : "${OPENGATEWAY_API_KEY:?}" "${VOYAGE_API_KEY:?}"
    if ! curl -sf "http://127.0.0.1:$PROXY/health" >/dev/null; then
      BENCH_PROXY_LOG="$STATE/proxy.jsonl" nohup "$DIR/.venv/bin/python" "$HERE/proxy.py" >"$STATE/proxy.log" 2>&1 &
      echo $! >"$STATE/proxy.pid"
    fi
    wait_for "http://127.0.0.1:$PROXY/health"
    if ! curl -sf "http://127.0.0.1:$PORT/health" >/dev/null; then
      env -u OPENGATEWAY_API_KEY -u VOYAGE_API_KEY MEM0_TELEMETRY=False BENCH_PROXY_URL="http://127.0.0.1:$PROXY" \
        MEM0_HISTORY_DB="$STATE/history.db" nohup "$STATE/venv/bin/python" -m uvicorn mem0_server:app --app-dir "$HERE" \
        --host 127.0.0.1 --port "$PORT" >"$STATE/server.log" 2>&1 &
      echo $! >"$STATE/server.pid"
    fi
    wait_for "http://127.0.0.1:$PORT/health"; echo "준비됨"; exit ;;
  down)
    for p in proxy server; do [[ -f "$STATE/$p.pid" ]] && kill "$(cat "$STATE/$p.pid")" 2>/dev/null; rm -f "$STATE/$p.pid"; done
    docker stop bench-qdrant >/dev/null 2>&1 || true; exit ;;
  latency | recut) MODE=$1; shift ;;
  *) MODE=run ;;
esac
PRODUCT="${1:?제품}"; BENCH="${2:?시험}"; NAME="${3:?이름}"; shift 3
case "$BENCH" in
  locomo) MOD=locomo; OPTS=(--resume) ;;
  longmemeval) MOD=longmemeval; OPTS=(--all-questions) ;;
  beam-1m) MOD=beam; OPTS=(--resume --chat-sizes 1M) ;;
  beam-10m) MOD=beam; OPTS=(--resume --chat-sizes 10M) ;;
  *) echo "모르는 시험: $BENCH"; exit 1 ;;
esac
if [[ "$PRODUCT" == folio ]]; then set -a; source "${FOLIO_BENCH_ENV:-$ROOT/bench/.state/folio.env}"; set +a; fi
cd "$DIR"; mkdir -p logs
export TZ=UTC OPENAI_API_KEY=proxy OPENAI_BASE_URL="http://127.0.0.1:$PROXY/answer-$NAME/v1"
export BENCH_JOURNAL_DIR="$STATE/journal/$NAME" BENCH_USAGE_LOG="$PWD/logs/$NAME-usage.jsonl"
if [[ "$MODE" == latency ]]; then FOLIO_RERANK_TRIES=1 exec .venv/bin/python -m benchmarks.common.latency "$PRODUCT" "$MOD" "$NAME" "$STATE/latency/$NAME.json" "$@"; fi
if [[ "$MODE" == recut ]]; then
  BENCH_MAX_TOKENS=16000 BENCH_USAGE_LOG="$PWD/logs/$NAME-long-usage.jsonl" PYTHONPATH="$DIR" \
    exec .venv/bin/python "$HERE/rerun_cut.py" "$MOD" "$NAME" deepseek/deepseek-v4.1-flash-eco
fi
exec .venv/bin/python -m "benchmarks.$MOD.run" --project-name "$NAME" --backend "$PRODUCT" --provider openai \
  --answerer-model deepseek/deepseek-v4.1-flash-eco --judge-model deepseek/deepseek-v4.1-flash-eco \
  --top-k 200 --top-k-cutoffs 200 --rpm 2000 --max-workers "${WORKERS:-10}" "${OPTS[@]}" "$@"
