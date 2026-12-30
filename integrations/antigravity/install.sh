#!/usr/bin/env bash
# Antigravity CLI(agy)에 folio-memory 플러그인 설치.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
stage="$work/folio-memory"
mkdir -p "$stage"
cp "$here/plugin.json" "$here/hooks.json" "$here/mcp_config.json" "$stage/"
cp -R "$here/bin" "$here/lib" "$stage/"
find "$stage" -name __pycache__ -type d -prune -exec rm -rf {} +
agy plugin validate "$stage"
agy plugin install "$stage"
echo "다음: python3 \"$here/bin/folio-memory\" login --server <내 Folio 주소> --agent <이 기기의 이름>"
