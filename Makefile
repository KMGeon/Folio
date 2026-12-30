# Folio 개발 명령 (폴더마다 따로 설치·시험한다)
.PHONY: setup hooks check check-repo check-changed check-boundaries check-memory check-server check-web e2e api-types check-api-types public sync site-docs test-integration

setup:            ## 세 폴더 설치 + git 훅
	cd memory && uv sync
	cd server && uv sync
	cd web && pnpm install
	$(MAKE) hooks

hooks:            ## git 훅. 워크트리를 지워도 훅이 남게 pre-commit 은 저장소 밖에 둔다
	uv tool install -q "pre-commit>=4"
	uv tool run "pre-commit>=4" install

public:           ## 공개 저장소 검사
	scripts/python.sh scripts/check_public.py

check-boundaries: ## 패키지·층 경계와 memory 안쪽 구조(순환·router 조회) 정적 검사
	scripts/python.sh scripts/check_boundaries.py
	./scripts/check_memory_structure.sh

check-changed:    ## 바뀐 파일에 해당하는 검사만 빠르게 실행
	scripts/python.sh scripts/check_changed.py

check-memory:
	cd memory && uv run ruff check src sdk tests && uv run pyright && uv run pytest -q

check-server:
	cd server && uv run ruff check . && uv run pyright && uv run pytest -q

check-web:
	cd web && pnpm lint && pnpm typecheck && pnpm test

e2e:              ## web을 빌드해 진짜 브라우저로 여는 시험 (서버는 흉내)
	cd web && pnpm build && pnpm e2e

api-types:        ## server·memory OpenAPI → web/src/lib/api/*.gen.ts
	scripts/gen_api_types.sh

API_TYPES := web/src/lib/api/schema.gen.ts web/src/lib/api/memory-schema.gen.ts

check-api-types: api-types  ## 다시 만든 web API 타입이 커밋된 것과 같은지 (다르면 make api-types 뒤 커밋)
	@if [ -n "$$(git status --porcelain -- $(API_TYPES))" ]; then \
		git --no-pager diff -- $(API_TYPES); \
		echo "web API 타입이 server·memory OpenAPI와 다릅니다 (또는 커밋 전입니다). make api-types 뒤 커밋하세요."; \
		exit 1; \
	fi

check: public check-repo check-memory check-server check-api-types check-web   ## 전체 검사

check-repo: check-boundaries  ## 폴더 하나에 속하지 않는 검사: 경계·복사본·버전 파일·스크립트
	scripts/python.sh integrations/sync.py --check
	scripts/python.sh scripts/sync_site_docs.py --check
	scripts/python.sh scripts/release.py check
	scripts/python.sh -m unittest discover -s scripts/tests
	scripts/python.sh -m unittest integrations/tests/test_sync_versions.py
	for f in selfhost/setup.sh selfhost/db/init.sh scripts/*.sh; do bash -n "$$f" || exit 1; done

sync:             ## memory/sdk → 플러그인 lib 복사
	scripts/python.sh integrations/sync.py

site-docs:        ## docs/guide/*.md → 공개 화면 /docs (web/src/content, web/public/docs)
	scripts/python.sh scripts/sync_site_docs.py

test-integration: ## memory 통합 시험 (docker compose)
	cd memory && uv run pytest -q tests/integration
