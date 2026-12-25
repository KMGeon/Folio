# plugins — 작업 안내

- `*/lib/`는 손으로 고치지 않는다. 원본은 `memory/sdk/src/folio_memory`, 복사는 `python3 plugins/sync.py`.
- 설정 파일(hooks.json, .mcp.json, plugin.json)을 바꾸면 `claude plugin validate plugins/claude-code`, `codex plugin marketplace add <저장소>` 뒤 `codex plugin add folio-memory@folio-memory`(별도 `CODEX_HOME`에서), `agy plugin validate`(install.sh가 모은 폴더).
- 훅은 실패해도 에이전트를 막지 않아야 한다 (종료 코드 0, 출력 없음).
  예외 둘, 모두 Stop: `unstick`(Claude Code·Codex)은 막혀서 물으며 멈추려 하고 관련 기억이 있을 때만 `decision: block`으로 이어 가게 한다 (사람 말 하나에 3번까지).
  `inbox-watch`(Claude Code, asyncRewake)는 새 편지가 있을 때만 종료 코드 2 + stderr 알림으로 대화를 깨운다.
- `inbox-watch`의 `timeout`(21900초)은 `inbox_watch.MAX_LIFETIME_SECONDS`(21600)보다 길어야 한다 (통합 시험이 확인).
- 기능을 바꾸면 세 `plugin.json`의 `version`을 SDK 판과 같이 올린다.
- Codex는 훅 허락, 글 길이 한도, MCP 환경 변수가 다르다. 고치기 전에 `plugins/codex/README.md`를 읽는다.
