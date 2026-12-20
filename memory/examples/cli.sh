#!/usr/bin/env bash
# CLI 예제. 처음 한 번: folio-memory login --server http://127.0.0.1:8890
set -euo pipefail
folio-memory status
folio-memory remember "리랭커 후보는 30개로 한다" --repo folio-memory
folio-memory search "리랭커 후보 몇 개" -k 3
folio-memory upload ~/.claude/projects/<프로젝트>/<세션>.jsonl     # 대화 기록 파일 직접 올리기
folio-memory pages
folio-memory page work folio-memory-config
folio-memory history work folio-memory-config
folio-memory usage --json
