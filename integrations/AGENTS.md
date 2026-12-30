# integrations — 작업 안내

`claude-code/` · `codex/` · `antigravity/` · `kimi/`는 SDK 복사본을 담은 플러그인이고 (`kimi/`는 나 프로필만 전한다), `hermes/`는 Hermes 프로세스 안에서 도는 파이썬 플러그인(`plugin.py`)과 표준 라이브러리만 쓰는 우편함 MCP다.
플러그인 공통 설정은 `plugins.md`, 사람이 처음 볼 목록은 `README.md`에 있다.

- `*/lib/`는 손으로 고치지 않는다. 원본은 `memory/sdk/src/folio_memory`, 복사는 `python3 integrations/sync.py`.
- 설정 파일(hooks.json, .mcp.json, plugin.json)을 바꾸면 `claude plugin validate integrations/claude-code`, `codex plugin marketplace add <저장소>` 뒤 `codex plugin add folio-memory@folio-memory`(별도 `CODEX_HOME`에서), `agy plugin validate`(install.sh가 모은 폴더).
- `plugins/antigravity`는 `integrations/antigravity`를 가리키는 링크다. 예전 안내대로 그 폴더에서 `install.sh`를 돌리는 사람을 위해 둔다.
- 훅은 실패해도 에이전트를 막지 않아야 한다 (종료 코드 0, 출력 없음).
  예외 둘, 모두 Stop: `unstick`(Claude Code·Codex)은 막혀서 물으며 멈추려 하고 관련 기억이 있을 때만 `decision: block`으로 이어 가게 한다 (사람 말 하나에 3번까지).
  `inbox-watch`(Claude Code, asyncRewake)는 새 편지가 있을 때만 종료 코드 2 + stderr 알림으로 대화를 깨운다.
- `inbox-watch`의 `timeout`(21900초)은 `inbox_watch.MAX_LIFETIME_SECONDS`(21600)보다 길어야 한다 (통합 시험이 확인).
- `hermes/`는 Hermes가 폴더째 패키지로 읽는다. 상대 import만 쓰고, 고치면 `hermes plugins validate integrations/hermes`를 돌린다. 메신저 대화에는 기억을 넣지 않는 것이 처음 값이다.
- 나 프로필은 사용자의 지침 파일 옆에 쓴다. 우리 머리글이 있는 파일과 우리 표시 사이만 고친다 (`brief_file.py`). 시험은 꼭 임시 `HOME`에서 돌린다.
- `kimi/kimi.plugin.json`의 `version`은 `sync.py`가 맞춘다. 손으로 고치지 않는다.
- 기능을 바꾸면 세 `plugin.json`과 `hermes/plugin.yaml`의 `version`을 SDK 판과 같이 올린다.
- Codex는 훅 허락, 글 길이 한도, MCP 환경 변수가 다르다. 고치기 전에 `integrations/codex/README.md`를 읽는다.
