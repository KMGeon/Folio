# folio-memory — Codex 플러그인

Codex에서 Folio 기억과 우편함을 쓰게 해 주는 플러그인이다. 설치와 쓰는 법은 [`docs/guide/codex.md`](../../docs/guide/codex.md)에 있다.

## 하는 일

처음 연결할 때 “Folio 기억과 우편함이 연결됐는지 확인해 줘”라고 말하면 `folio-setup`이 서버 상태와 우편함 이름을 따로 확인한다. 토큰은 본인 터미널의 로그인 명령에 입력한다.

| 스킬 | 어떤 때 쓰나 |
|---|---|
| [folio-setup](skills/folio-setup/SKILL.md) | 설치 뒤 로그인, 연결 확인, 훅 허락 안내 |
| [search](skills/search/SKILL.md) | 지난 결정을 찾고 근거와 이전 버전 확인 |
| [remember](skills/remember/SKILL.md) | 새로 정하거나 바로잡은 사실을 기억에 남기기 |

| 때 (훅) | 하는 일 |
|---|---|
| `SessionStart` | 나 프로필(공용 칸)과 이 에이전트 칸을 대화에 넣는다. 서버가 답하지 않으면 마지막으로 받은 글을 넣는다. 안 읽은 편지가 있으면 화면에 한 줄 |
| `UserPromptSubmit` | 관련 기억을 검색해 넣는다. 안 읽은 편지가 있으면 질문마다 화면에 한 줄. 편지는 시키면 연다 |
| `Stop` | 대화 기록 파일에서 새 줄만 올린다. 막혀서 물으며 멈추려 하면 전에 푼 방법을 보여 준다 |
| `SessionEnd` | 중간에 멈춘 차례처럼 아직 안 올라간 줄을 올리고, 남은 대화의 노트를 바로 뽑게 한다 |
| MCP 도구 | `memory_*` · `inbox_*` (Claude Code 플러그인과 같다) |

## Codex라서 다른 점

- 마켓 파일은 저장소 뿌리의 `.agents/plugins/marketplace.json`이다. Codex는 이것을 `.claude-plugin/marketplace.json`보다 먼저 읽는다.
- 전역 지침은 파일 하나(`AGENTS.md`)만 읽으므로 나 프로필을 파일로 두지 않는다. `AGENTS.md`는 고치지 않는다. 이어서 여는 대화에는 내용이 바뀌었을 때만 다시 넣는다.
- 훅은 사람이 허락해야 돈다. 허락은 플러그인 폴더의 내용과 묶여 있어 판을 올리면 다시 허락해야 한다. 그래서 스스로 업데이트하지 않는다 (`release.py`).
- 훅이 넣는 글은 처음 값으로 2,500토큰에서 잘린다. 브리프가 잘리지 않게 `additionalContextLimit`을 0으로 둔다.
- MCP 서버에는 `.mcp.json`의 `env_vars`에 적은 환경 변수만 넘어간다. SDK가 읽는 변수를 더하면 여기에도 더한다.
- 에이전트 이름은 다른 플러그인과 같이 쓰는 설정 파일에서 읽는다. Codex만 다른 이름을 쓰려면 Codex를 여는 환경에 `FOLIO_MEMORY_AGENT`를 넣고 `codex --no-daemon`으로 연다. 뒤에서 도는 서버가 떠 있으면 옛 이름이 남을 수 있다.
- 대화 기록에서는 화면에 보인 말(`event_msg`)만 읽는다. `response_item`에는 훅이 넣은 기억과 환경 안내까지 섞여 있다.
- 쉬는 대화를 깨우는 훅(Claude Code의 `asyncRewake`)이 없다.

## 고치는 법

`.codex-plugin/plugin.json`에 설치 화면 설명과 예시 질문, 처음 연결할 때 쓸 스킬을 적는다. 그림과 스킬의 경로는 이 플러그인 폴더를 기준으로 한다. `assets/icon.png`는 웹의 `web/src/app/icon.png`를 설치 묶음에 복사한 파일이다.

`lib/folio_memory`는 `memory/sdk/src/folio_memory`의 복사본이다. 원본을 고친 뒤 `python3 integrations/sync.py`를 돌린다.
훅의 도구 이름은 `--agent codex`. 고친 것을 써 보려면 `codex plugin marketplace add <이 저장소 폴더>` 뒤 `codex plugin add folio-memory@folio-memory`.
