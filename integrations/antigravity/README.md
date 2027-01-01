# folio-memory — Antigravity 플러그인

Antigravity에서 Folio 기억과 우편함을 쓰게 해 주는 플러그인이다.

## 하는 일

| 때 | 하는 일 |
|---|---|
| 세션 시작 | 나 프로필(공용 칸)과 이 에이전트 칸을 `~/.gemini/config/rules/folio-profile.md`(`trigger: always_on`)에 쓴다. 파일로 읽으므로 대화에는 넣지 않는다 |
| 프롬프트마다 | 관련 기억을 검색해 넣는다 (3개까지, 기억 하나는 800자까지. 재정렬 점수가 0.7 이상인 것, 재정렬 모델이 없는 서버에서는 질문의 낱말이 글에 들어 있는 것만. 날짜·출처 표시, 세션 안에서 같은 기억은 한 번만) |
| 대답이 끝날 때 | 대화 기록 파일에서 새 줄만 서버로 올린다. 비밀값은 올리기 전에 가린다 |
| 프롬프트마다 (우편함) | 안 읽은 편지가 늘었으면 대화에 한 줄. 에이전트는 지금 요청을 끝낸 뒤 편지를 연다 |
| MCP 도구 | `memory_search` · `memory_related` · `memory_page` · `memory_remember` · `memory_history` · `memory_brief` · `memory_brief_update` · `inbox_send` · `inbox_read` · `inbox_reply` · `inbox_done` · `inbox_agents` |

Antigravity에는 쉬는 대화를 깨우는 훅(Claude Code의 `asyncRewake`)이 없다. 그래서 새 편지는 다음 질문 때 알린다.

기억 정리(노트 추출, 페이지 드림)는 서버 작업자가 한다. 플러그인은 올리고, 읽기만 한다.
서버가 꺼져 있거나 토큰이 없어도 대화를 막지 않는다. 오류는 `~/.local/state/folio-memory/hook.log`에만 남는다.

## 나 프로필이 들어가는 자리

- `GEMINI.md`와 `AGENTS.md`는 고치지 않는다. 같은 이름의 규칙 파일을 사용자가 만들어 뒀으면 덮어쓰지 않고 대화에 넣는다.
- 서버에 못 닿으면 마지막 파일이 그대로 쓰인다. 지금 바로 다시 쓰려면 `python3 bin/folio-memory profile sync --agent antigravity`.
- 위치와 한도(파일 하나에 24,000바이트)는 [공식 문서](https://antigravity.google/docs/rules)를 따른다. 새로 쓴 글을 바로 그 세션부터 읽는지는 아직 확인하지 못했다. 늦어도 다음 세션부터 보인다.

## 설치

```
./install.sh   # agy plugin validate → agy plugin install
```
프롬프트 검색은 `PreInvocation` 훅의 턴 첫 호출에서만 한다. 하위 대화(하위 에이전트)에서는 하지 않는다.

## 토큰 넣기 (한 번, 모든 에이전트 공통)

```
python3 bin/folio-memory login --server https://<도메인> --agent laptop
```

`server_url = https://<도메인>`(우편함), `url = https://<도메인>/memory`(기억) 둘 다 저장한다.
`laptop` 자리에는 이 기기의 에이전트 이름을 적는다. 다른 플러그인에서 이미 로그인했다면 `python3 bin/folio-memory set-agent <이름>`만 하면 된다.
토큰은 화면에 안 보이게 입력되고 `~/.config/folio-memory/config.json`(권한 600)에 저장된다.
환경 변수 `FOLIO_MEMORY_URL` · `FOLIO_MEMORY_SERVER_URL` · `FOLIO_MEMORY_API_KEY` · `FOLIO_MEMORY_AGENT`로도 줄 수 있다.

## 고치는 법

`lib/folio_memory`는 `memory/sdk/src/folio_memory`의 복사본이다. 원본을 고친 뒤 `python3 integrations/sync.py`를 돌린다.
훅의 도구 이름은 `--agent antigravity`.
