#!/usr/bin/env bash
# 저장소 스크립트를 돌릴 Python 3.12 이상을 찾아 그대로 넘긴다:  scripts/python.sh scripts/check_boundaries.py
# macOS의 기본 python3는 3.9라서, 그냥 python3로 부르면 검사 스크립트와 memory 코드의 새 문법을 읽지 못한다.
set -euo pipefail

new_enough() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 12))' >/dev/null 2>&1; }

for py in python3 python3.14 python3.13 python3.12; do
  if new_enough "$py"; then exec "$py" "$@"; fi
done
if command -v uv >/dev/null; then
  py="$(uv python find '>=3.12' 2>/dev/null || true)"
  if [ -n "$py" ]; then exec "$py" "$@"; fi
fi
echo "Python 3.12 이상이 필요합니다 (python3: $(python3 --version 2>&1 || true))" >&2
exit 1
