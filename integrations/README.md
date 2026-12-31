# Folio 연동 모음

Folio를 에이전트에 붙이는 코드와 설정이 모두 이 폴더에 있습니다. 처음 붙일 때는 [방식 고르기와 설치 순서](../docs/guide/integrations.md)를 따라가세요. 아래에서 각 에이전트가 실제로 읽는 설정과 연결을 확인할 방법을 찾을 수 있습니다. 모두 macOS, 리눅스, 윈도우의 WSL에서 돌고 Python 3.10 이상이 필요합니다. 플러그인만 설치했다면 `folio-memory` 자리에 [플러그인에 든 명령](../docs/guide/cli.md#플러그인만-설치했다면)을 씁니다.

## 에이전트별 설정

| 연동 | 설정과 실행 파일 | 연결 확인 |
|---|---|---|
| [Claude Code](../docs/guide/claude-code.md) | [마켓](../.claude-plugin/marketplace.json) · [플러그인](claude-code/.claude-plugin/plugin.json) · [훅](claude-code/hooks/hooks.json) · [MCP](claude-code/.mcp.json) | 새 세션에서 브리프를 읽고 답변이 끝나면 새 편지를 기다립니다. |
| [Codex](../docs/guide/codex.md) | [마켓](../.agents/plugins/marketplace.json) · [플러그인](codex/.codex-plugin/plugin.json) · [훅](codex/hooks/hooks.json) · [MCP](codex/.mcp.json) | [첫 연결 점검](codex/skills/folio-setup/SKILL.md)으로 상태를 봅니다. 자동 동작은 `/hooks`에서 허락합니다. |
| [Antigravity](../docs/guide/antigravity.md) | [설치](antigravity/install.sh) · [플러그인](antigravity/plugin.json) · [훅](antigravity/hooks.json) · [MCP](antigravity/mcp_config.json) | `agy`를 다시 열고 질문을 보냅니다. 첫 호출에서 기억과 새 편지 알림을 확인합니다. |
| [Kimi](kimi/README.md) | [플러그인](kimi/kimi.plugin.json) | `folio-memory profile sync --agent kimi`가 고친 파일에서 Folio 구역을 봅니다. 나 프로필만 전합니다. |
| [Hermes](hermes/README.md) | [플러그인](hermes/plugin.yaml) · [우편함 MCP](hermes/folio_inbox_mcp.py) · [웹훅](../docs/guide/inbox-webhook.md) | `hermes mcp test folio`로 도구 두 개를 찾고, 주소록의 `you`를 확인합니다. 웹훅은 별도로 시험합니다. |

Claude Code·Codex·Antigravity 플러그인의 공통 설정과 훅 동작은 [플러그인 안내](plugins.md)에, 버전별 변경은 [변경 기록](CHANGELOG.md)에 있습니다.

## 직접 만든 앱과 스크립트

| 필요한 일 | 시작점 | 데이터를 바꾸지 않고 해 볼 일 |
|---|---|---|
| 다른 MCP 에이전트에 도구 붙이기 | [MCP 설정](../docs/guide/mcp.md) | `tools/list`에서 쓸 도구를 확인합니다. 명령으로 붙이면 우편함 도구도 있습니다. |
| 터미널에서 찾기 | [명령줄](../docs/guide/cli.md) | `folio-memory status`와 `folio-memory inbox agents`를 실행합니다. |
| 파이썬 앱에서 찾기 | [SDK](../docs/guide/usage.md) · [챗봇 예제](../docs/guide/cookbook-chatbot.md) | `MemoryClient().recall("연결 확인")`과 `InboxClient().agents()`를 부릅니다. |
| 다른 언어로 붙이기 | [기억 검색](../docs/guide/search-memory.md) · [우편함](../docs/guide/inbox.md) | `POST /memory/api/memory/recall`과 `GET /mcp/inbox/agents`를 호출합니다. |

## 이 저장소에서 확인하기

저장소 맨 위에서 실행합니다. 첫 명령은 서버 주소나 토큰 없이 Hermes가 제공하는 도구 이름과 입력 형식을 보여 줍니다.

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python3 integrations/hermes/folio_inbox_mcp.py
python3 integrations/sync.py --check
python3 scripts/sync_site_docs.py --check
```

[개발 환경](../CONTRIBUTING.md)을 준비한 뒤 다음 시험을 돌립니다. Hermes 시험은 HTTP 응답을 흉내 내고, 플러그인 통합 시험은 Docker에서 가짜 AI 모델을 씁니다.

```bash
(cd server && uv run pytest -q tests/test_hermes_inbox_mcp.py)
make test-integration
```

플러그인 공통 코드는 [SDK](../memory/sdk/src/folio_memory/)에서 고치고 `make sync`로 복사합니다. [Hermes 안내](hermes/README.md)는 웹의 `/docs/hermes`에도 실립니다. 안내를 고친 뒤에는 `make site-docs`를 실행합니다.
