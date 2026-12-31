#!/usr/bin/env bash
# 벤치마크용 Folio 기억 서버를 내 컴퓨터에 띄운다: 임시 Postgres 컨테이너 + uvicorn (작업자 없음, 드림은 손으로).
#   bench/scripts/folio_up.sh          # 띄우기 (이미 떠 있으면 그대로)
#   bench/scripts/folio_up.sh down     # 끄고 DB 버리기
#   FOLIO_BENCH_PGDATA=<빈 폴더> bench/scripts/folio_up.sh   # DB 자료를 이 폴더에 둔다: 컨테이너가 꺼져도 남고 down 도 지우지 않는다.
#       LongMemEval·BEAM 은 수십 GB 가 되어 도커 디스크를 채우므로 꼭 준다
# AI 키는 bench/.env 에서 읽는다. 운영과 같은 모델: voyage-4-lite 임베딩, rerank-3-lite, 드림 claude-sonnet-5-5.
# 접속 정보는 bench/.state/folio.env 에 남는다 (관리자 키는 이 컴퓨터에서만 쓰는 무작위 값).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
STATE="$ROOT/bench/.state"
PG=fm-locomo-pg
PG_PORT="${FOLIO_BENCH_PG_PORT:-5544}"
API_PORT="${FOLIO_BENCH_API_PORT:-8891}"
mkdir -p "$STATE"

if [[ "${1:-}" == "down" ]]; then
  [[ -f "$STATE/folio.pid" ]] && kill "$(cat "$STATE/folio.pid")" 2>/dev/null || true
  docker rm -f "$PG" >/dev/null 2>&1 || true
  rm -f "$STATE/folio.pid" "$STATE/folio.env"
  echo "folio bench: down"
  exit 0
fi

if ! docker ps --format '{{.Names}}' | grep -qx "$PG"; then
  VOL=()
  if [[ -n "${FOLIO_BENCH_PGDATA:-}" ]]; then mkdir -p "$FOLIO_BENCH_PGDATA"; VOL=(-v "$FOLIO_BENCH_PGDATA:/var/lib/postgresql/data"); fi
  docker run -d --rm --name "$PG" --shm-size=1g ${VOL[@]+"${VOL[@]}"} -e POSTGRES_PASSWORD=bench -e POSTGRES_DB=fm \
    -p "127.0.0.1:$PG_PORT:5432" folio-memory-postgres:0.8.7-bigm \
    -c shared_buffers=2GB -c max_wal_size=8GB -c synchronous_commit=off >/dev/null
  for _ in $(seq 60); do docker exec "$PG" pg_isready -U postgres -d fm >/dev/null 2>&1 && break; sleep 1; done
  sleep 2
fi

if [[ ! -f "$STATE/folio.env" ]]; then
  cat >"$STATE/folio.env" <<EOF
MEMORY_DATABASE_URL=postgresql://postgres:bench@127.0.0.1:$PG_PORT/fm
MEMORY_DEFAULT_ACCOUNT=locomo
MEMORY_ADMIN_KEY=$(python3 -c 'import secrets;print(secrets.token_hex(16))')
MEMORY_DREAM_DELAY_SECONDS=86400
MEMORY_EXTRACT_QUIET_SECONDS=86400
MEMORY_EXTRACT_EVERY_TURNS=0
FOLIO_BENCH_URL=http://127.0.0.1:$API_PORT
EOF
fi
set -a; source "$STATE/folio.env"; set +a

cd "$ROOT/memory"
uv run -q folio-memory-server migrate >/dev/null
if [[ -f "$STATE/folio.pid" ]] && kill -0 "$(cat "$STATE/folio.pid")" 2>/dev/null; then
  echo "folio bench: already up at $FOLIO_BENCH_URL"
  exit 0
fi
nohup uv run -q --env-file "$ROOT/bench/.env" uvicorn folio_memory_server.main:app --host 127.0.0.1 --port "$API_PORT" --workers 4 \
  >"$STATE/folio.log" 2>&1 &
echo $! >"$STATE/folio.pid"
for _ in $(seq 60); do curl -sf "$FOLIO_BENCH_URL/health" >/dev/null && break; sleep 1; done
curl -sf "$FOLIO_BENCH_URL/health" >/dev/null && echo "folio bench: up at $FOLIO_BENCH_URL" || { echo "folio bench: failed, see $STATE/folio.log"; exit 1; }
