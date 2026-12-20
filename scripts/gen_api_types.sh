#!/usr/bin/env bash
# server·memory OpenAPI → web 타입 (web/src/lib/api/*.gen.ts). 손으로 고치지 않는다.
# --default-non-nullable false: 기본값이 있는 칸은 보낼 때 빼도 된다 (요청 모양이 맞게 나온다).
# OpenAPI 문서 원본은 web/.openapi/ 에 남긴다 (git 제외, 매번 덮어씀).
#   make api-types        다시 만든다
#   make check-api-types  다시 만들어 보고 커밋된 것과 다르면 실패 (CI)
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
docs="$root/web/.openapi"
mkdir -p "$docs"

(cd "$root/server" && uv run --quiet folio-server openapi) >"$docs/server.json"
(cd "$root/memory" && uv run --quiet folio-memory-server openapi) >"$docs/memory.json"

cd "$root/web"
pnpm exec openapi-typescript .openapi/server.json --default-non-nullable false -o src/lib/api/schema.gen.ts
pnpm exec openapi-typescript .openapi/memory.json --default-non-nullable false -o src/lib/api/memory-schema.gen.ts
