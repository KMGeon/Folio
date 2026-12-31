#!/usr/bin/env bash
# CLI 예제. 처음 한 번: folio-memory login --server http://localhost:8080
#   bash cli.sh [대화 기록 파일]
set -euo pipefail
folio-memory status
folio-memory remember "배포는 금요일에 하지 않는다" --repo shop
folio-memory search "배포 언제 하면 안 돼?" -k 3
if [ $# -gt 0 ]; then folio-memory upload "$1"; fi     # 대화 기록 파일 직접 올리기
folio-memory pages
folio-memory page playbook shop-deploy || true         # 드림이 만든 페이지 (30분쯤 뒤에 생긴다. 없으면 없다고 알린다)
folio-memory history playbook shop-deploy || true
folio-memory --json usage
