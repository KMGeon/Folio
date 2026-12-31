#!/usr/bin/env bash
# memory 안쪽 구조 검사와 그 검사의 시험을 함께 돌린다 (make check-boundaries · CI).
# memory 코드는 Python 3.12 문법을 쓰므로 3.12 이상으로만 읽는다. 검사할 파일이나 시험이 없으면 실패한다.
set -euo pipefail
cd "$(dirname "$0")/.."

TESTS=scripts/tests/test_check_memory_structure.py

scripts/python.sh scripts/check_memory_structure.py

if [ ! -f "$TESTS" ]; then
  echo "check_memory_structure: 시험 파일이 없습니다 ($TESTS)" >&2
  exit 1
fi
# 3.12부터 unittest는 돌린 시험이 0개면 실패(종료 코드 5)한다.
scripts/python.sh -m unittest "$TESTS"
