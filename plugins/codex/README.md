# folio-memory — Codex 플러그인

Codex에서 folio-memory(개인 기억 서버)를 쓰게 해 주는 플러그인이다. 설치와 쓰는 법은 [`docs/codex.md`](../../docs/codex.md)에 있다.

## 하는 일

| 때 (훅) | 하는 일 |
|---|---|
| `SessionStart` | 브리프(공용 + 이 토큰의 에이전트 칸)를 대화에 넣는다. 안 읽은 편지가 있으면 화면에 한 줄 |
| `UserPromptSubmit` | 관련 기억을 검색해 넣는다. 안 읽은 편지가 있으면 화면에 한 줄 |
| `Stop` | 대화 기록 파일에서 새 줄만 올린다. 막혀서 물으며 멈추려 하면 전에 푼 방법을 보여 준다 |
| `SessionEnd` | 중간에 멈춘 차례처럼 아직 안 올라간 줄을 올린다 |
| MCP 도구 | `memory_*` · `inbox_*` (Claude Code 플러그인과 같다) |

## Codex라서 다른 점

- 마켓 파일은 저장소 뿌리의 `.agents/plugins/marketplace.json`이다. Codex는 이것을 `.claude-plugin/marketplace.json`보다 먼저 읽는다.
- 훅은 사람이 허락해야 돈다. 허락은 플러그인 폴더의 내용과 묶여 있어 판을 올리면 다시 허락해야 한다. 그래서 스스로 업데이트하지 않는다 (`release.py`).
- 훅이 넣는 글은 처음 값으로 2,500토큰에서 잘린다. 브리프가 잘리지 않게 `additionalContextLimit`을 0으로 둔다.
- MCP 서버에는 `.mcp.json`의 `env_vars`에 적은 환경 변수만 넘어간다. SDK가 읽는 변수를 더하면 여기에도 더한다.
- 대화 기록에서는 화면에 보인 말(`event_msg`)만 읽는다. `response_item`에는 훅이 넣은 기억과 환경 안내까지 섞여 있다.
- 쉬는 대화를 깨우는 훅(Claude Code의 `asyncRewake`)이 없다.

## 고치는 법

`lib/folio_memory`는 `memory/sdk/src/folio_memory`의 복사본이다. 원본을 고친 뒤 `python3 plugins/sync.py`를 돌린다.
훅 에이전트 이름은 `--agent codex`. 고친 것을 써 보려면 `codex plugin marketplace add <이 저장소 폴더>` 뒤 `codex plugin add folio-memory@folio-memory`.
