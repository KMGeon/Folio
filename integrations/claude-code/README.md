# folio-memory — Claude Code 플러그인

Claude Code에서 folio-memory(개인 기억 서버)를 쓰게 해 주는 플러그인이다.

## 하는 일

| 때 | 하는 일 |
|---|---|
| 세션 시작 | 나 프로필(공용 칸)과 이 에이전트 칸(예: `laptop`)을 `~/.claude/rules/folio-profile.md`에 쓴다. Claude Code가 그 세션부터 스스로 읽는다. `CLAUDE.md`는 고치지 않는다 |
| 프롬프트마다 | 관련 기억을 검색해 넣는다 (5개까지. 재정렬 점수가 0.5 이상인 것, 재정렬 모델이 없는 서버에서는 질문의 낱말이 글에 들어 있는 것만. 날짜·출처 표시, 세션 안에서 같은 기억은 한 번만) |
| 대답이 끝날 때 | 대화 기록 파일에서 새 줄만 서버로 올린다. 비밀값은 올리기 전에 가린다 |
| 막혀서 물으며 멈추려 할 때 | 전에 푼 방법을 기억에서 찾아 이어 가게 한다 (끄기 `FOLIO_MEMORY_UNSTICK=false`) |
| 대답이 끝난 뒤 (뒤에서) | 우편함을 30초마다 보고, 새 편지가 오면 쉬고 있는 대화를 깨워 편지를 처리하고 답장한다 |
| 프롬프트마다 (우편함) | 안 읽은 편지가 늘었으면 한 줄 알림 |
| MCP 도구 | `memory_search` · `memory_related` · `memory_page` · `memory_remember` · `memory_history` · `memory_brief` · `memory_brief_update` · `inbox_send` · `inbox_read` · `inbox_reply` · `inbox_done` · `inbox_agents` |

기억 정리(노트 추출, 페이지 드림)는 서버 작업자가 한다. 플러그인은 올리고, 읽기만 한다.
서버가 꺼져 있거나 키가 없어도 대화를 막지 않는다. 오류는 `~/.local/state/folio-memory/hook.log`에만 남는다.

## 설치

```
claude plugin marketplace add <이 저장소>
claude plugin install folio-memory
```
또는 개발 중에는 `claude --plugin-dir integrations/claude-code`.

## 키 설정 (한 번, 모든 에이전트 공통)

```
python3 bin/folio-memory login --server https://<도메인> --agent laptop
```

`server_url = https://<도메인>`(우편함), `url = https://<도메인>/memory`(기억) 둘 다 저장한다.
`laptop` 자리에는 이 기기의 에이전트 이름을 적는다. 우편함 주소이자 브리프 칸 이름이다. 나중에 바꾸려면 `python3 bin/folio-memory set-agent <이름>`.
키(server 토큰)는 화면에 안 보이게 입력되고 `~/.config/folio-memory/config.json`(권한 600)에 저장된다.
환경 변수 `FOLIO_MEMORY_URL` · `FOLIO_MEMORY_SERVER_URL` · `FOLIO_MEMORY_API_KEY` · `FOLIO_MEMORY_AGENT`로도 줄 수 있다.
0.2.0 때 만든 설정(우편함 주소 없음)은 `python3 bin/folio-memory set-server https://<도메인>` 한 번이면 된다. 자세한 것은 `integrations/plugins.md`.

## 나 프로필이 들어가는 자리

| 상황 | 읽는 파일 |
|---|---|
| 보통 | `$CLAUDE_CONFIG_DIR/rules/folio-profile.md` (없으면 `~/.claude/rules/`) |
| 유저 `CLAUDE.md`가 이미 `@…/folio-memory/brief/claude-code.md`를 가져옴 | 그 파일만. 같은 글이 두 번 들어가지 않게 rules 파일은 지운다 |
| 같은 이름의 파일을 사용자가 만들어 둠 | 덮어쓰지 않고 대화에 넣는다 |

- 공용 칸은 참고 정보다. 지침 파일과 지금 요청이 우선한다는 안내가 그 앞에 붙는다.
- 서버에 못 닿으면 마지막 파일이 그대로 쓰인다. 지금 바로 다시 쓰려면 `python3 bin/folio-memory profile sync`.
- 공용 칸은 드림이 대화를 보고 자동으로 고친다. 이 기기 칸은 에이전트가 `memory_brief` → `memory_brief_update` 도구로 고친다("이 기기에선 앞으로 X").
- 예전 방식인 `folio-memory brief install`(유저 `CLAUDE.md` 끝에 `@브리프 파일` 한 줄)도 그대로 된다. 새로 할 필요는 없다.

## 고치는 법

`lib/folio_memory`는 `memory/sdk/src/folio_memory`의 복사본이다. 원본을 고친 뒤 `python3 integrations/sync.py`를 돌린다.
훅 에이전트 이름은 `--agent claude-code`.
