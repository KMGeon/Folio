#!/usr/bin/env bash
# Hindsight 오픈소스 서버를 내 맥 docker 로 띄운다 (내장 Postgres, 추출 모델 gpt-4.1-mini, OpenAI 키는 Doppler).
#   bench/scripts/hindsight_up.sh        # 띄우기
#   bench/scripts/hindsight_up.sh down   # 끄기 (데이터는 bench/.state/hindsight-pg0 에 남음)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
NAME=hs-locomo
if [[ "${1:-}" == "down" ]]; then docker rm -f "$NAME" >/dev/null 2>&1 || true; echo "hindsight: down"; exit 0; fi
if docker ps --format '{{.Names}}' | grep -qx "$NAME"; then echo "hindsight: already up"; exit 0; fi
mkdir -p "$ROOT/bench/.state/hindsight-pg0"
doppler run -p kmgeon -c dev --only-secrets OPENAI_API_KEY -- sh -c '
  docker run -d --rm --name '"$NAME"' -p 127.0.0.1:8888:8888 \
    -e HINDSIGHT_API_LLM_PROVIDER=openai -e HINDSIGHT_API_LLM_API_KEY="$OPENAI_API_KEY" \
    -e HINDSIGHT_API_LLM_MODEL=gpt-4.1-mini \
    -v '"$ROOT"'/bench/.state/hindsight-pg0:/home/hindsight/.pg0 `# allow-public: Hindsight 이미지 안 경로` \
    images.hindsight.ai/hindsight:latest >/dev/null'
for _ in $(seq 180); do curl -sf http://127.0.0.1:8888/health >/dev/null 2>&1 && break; sleep 2; done
curl -sf http://127.0.0.1:8888/health >/dev/null && echo "hindsight: up at http://127.0.0.1:8888" || { echo "hindsight: not healthy, docker logs $NAME"; exit 1; }
