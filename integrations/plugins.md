# 플러그인

| 폴더 | 에이전트 | 붙는 방식 |
|---|---|---|
| `claude-code/` | Claude Code | 훅(SessionStart·UserPromptSubmit·Stop·PreCompact·SessionEnd) + stdio MCP. Stop에 우편함 지켜보기(asyncRewake) |
| `codex/` | OpenAI Codex | 훅(SessionStart·UserPromptSubmit·Stop·SessionEnd) + stdio MCP. 입력·출력 모양은 Claude Code와 같다 |
| `antigravity/` | Google Antigravity (agy) | 훅(SessionStart·PreInvocation·Stop) + stdio MCP. 입력 camelCase, 출력 injectSteps |
| `kimi/` | Kimi Code CLI | 훅(SessionStart)만. 나 프로필을 전하고, 대화는 올리지 않는다 |

플러그인의 코드는 모두 같다: `bin/folio-memory`가 `lib/folio_memory`(SDK 복사본)를 부른다.
에이전트마다 다른 것은 설정 파일(훅 이름·입력 모양)뿐이고, 그 차이는 `folio_memory/hooks.py`의 `normalize`·`emit`에 모여 있다.

```
python3 integrations/sync.py          # memory/sdk → 각 플러그인 lib/ 복사
python3 integrations/sync.py --check  # 복사본이 원본과 같은지 (통합 테스트가 확인)
```

## 나 프로필을 전하는 자리

공용 칸(나 프로필)과 이 에이전트 칸을 세션마다 AI가 읽는 자리에 둔다. 코드는 `folio_memory/brief_file.py` 한 곳이다.

| AI | 자리 | 새 글이 보이는 때 |
|---|---|---|
| Claude Code | `$CLAUDE_CONFIG_DIR/rules/folio-profile.md` (없으면 `~/.claude/rules/`). `CLAUDE.md`가 옛 브리프 파일을 `@경로`로 가져오면 그 길만 | 그 세션부터 (2.1.358에서 확인) |
| Antigravity | `~/.gemini/config/rules/folio-profile.md` | 늦어도 다음 세션 (문서로만 확인) |
| Codex | 세션 시작 훅이 대화에 | 그 세션부터 |
| Hermes | 시스템 안내문 | 새 대화부터 |
| Kimi | `$KIMI_CODE_HOME/AGENTS.md` (없으면 `~/.kimi-code/`) 안의 Folio 구역 | 늦어도 다음 세션 (문서로만 확인) |

- 공용 칸 앞에 "참고 정보이며 지침 파일과 지금 요청이 우선"이라는 안내가 붙는다. 에이전트 칸은 그 에이전트의 지침이라 붙지 않는다.
- 우리 머리글이 있는 파일과 우리 표시 사이만 고친다. 바뀌었을 때만 쓰고, 링크와 권한은 그대로 둔다.
- 서버가 답하지 않으면 마지막 글이 남는다. 대화에 넣는 AI(Codex 등)는 상태 폴더의 `brief/<도구>-<에이전트 이름>.md`(이름을 정하지 않았으면 `brief/<도구>.md`)에 받아 둔 글을 쓴다. 그 이름으로 받은 글이 없으면 넣지 않는다. 정상 응답이 비어 있을 때만 글을 비운다.
- 못 쓴 이유는 `~/.local/state/folio-memory/hook.log`에 남는다. 손으로 쓰기: `folio-memory profile sync --agent claude-code|antigravity|kimi`.
- 프로필은 폴더와 상관없이 받는다. `FOLIO_MEMORY_SKIP_DIRS`의 폴더에서도 대화와 질문은 나가지 않는다.

## 설정: 주소 두 개

| 칸 (`~/.config/folio-memory/config.json`) | 환경 변수 | 뜻 |
|---|---|---|
| `url` | `FOLIO_MEMORY_URL` | 기억(memory) 주소 `https://<도메인>/memory` |
| `server_url` | `FOLIO_MEMORY_SERVER_URL` | server 뿌리 주소 `https://<도메인>`. 우편함 `/mcp/inbox*`가 여기 있다 |
| `api_key` | `FOLIO_MEMORY_API_KEY` | server 토큰. 여러 기기와 프로그램이 하나를 같이 써도 된다 |
| `agent` | `FOLIO_MEMORY_AGENT` | 이 기기의 에이전트 이름 (예: `laptop`). 우편함 주소이자 브리프 칸 이름이다 |

```
folio-memory login --server https://<도메인> --agent laptop   # 주소 둘과 키, 이름 저장: url = 그 주소 + /memory
folio-memory --url http://127.0.0.1:8890 login     # 개발: memory에 바로 (우편함 없음)
folio-memory set-server https://<도메인>            # 옛 설정에 server_url만 더하기 (키는 그대로)
folio-memory set-agent laptop                      # 에이전트 이름만 정하기 (지우기: set-agent --clear)
folio-memory status                                # 기억·우편함·에이전트 이름 확인
```

`/memory`는 server가 memory를 넘겨주는 경로(`docs/CONTRACTS.md` 4장)라서 `login --server`가 붙인다.
거꾸로 `url`에서 `server_url`을 짐작해 만들지는 않는다.
`login`을 다시 해도 새로 주지 않은 `agent`와 `profile`은 그대로 남는다.

### 에이전트 이름 정하기

에이전트 이름은 "이 요청을 누가 보냈나"를 server에 알리는 이름표다. 다른 에이전트는 이 이름으로 편지를 보내고, 브리프도 이 이름의 칸을 받는다.

- 영어 소문자·숫자·하이픈으로 40자까지 쓴다. `me`와 `shared`는 쓸 수 없다.
- 순서는 환경 변수 `FOLIO_MEMORY_AGENT`가 먼저, 그다음이 설정 파일이다.
- 한 기기의 Claude Code · Codex · Antigravity는 설정 파일이 하나라 이름도 하나를 같이 쓴다. 도구마다 다른 이름을 쓰려면 그 도구를 여는 환경에 `FOLIO_MEMORY_AGENT`를 넣거나, `FOLIO_MEMORY_CONFIG`로 설정 파일을 나눈다.
- 한 컴퓨터에서 이름이 다른 Claude Code를 같이 쓰려면 `CLAUDE_CONFIG_DIR`도 나눈다. 브리프 파일이 설정 폴더마다 하나라, 나누지 않으면 나중에 연 세션의 칸으로 덮인다.
- 이름을 바꾸면 열려 있는 세션도 다음 요청부터 새 이름을 쓴다. 전 이름으로 열어 둔 편지는 새 이름으로 답할 수 없다. 환경 변수로 정한 이름은 그 도구를 다시 열어야 바뀐다.
- 이름을 정하지 않으면 토큰에 고정된 이름이 쓰인다. 전에 만든 토큰은 그대로 쓰면 된다. 고정된 이름도 없으면 기억은 되고 우편함은 쓸 수 없다.
- 토큰에 다른 이름이 고정되어 있으면 server가 거절한다. 훅은 실패해도 조용하니 이름을 바꾼 뒤에는 `folio-memory status`를 본다. 내 이름과 그 이름이 온 곳, server가 거절한 이유가 나온다.

모든 요청의 머리글 `X-Agent-Id`에 이 이름이, `X-Agent-Tool`에 도구 이름(`claude-code` · `codex` · `antigravity` · `kimi` · `cli` · `mcp` · `hermes`)이 실린다.
명령의 `--agent`는 두 가지다: `login`·`status`에서는 에이전트 이름, `hook`·`profile sync`에서는 도구 이름이다.

### 0.2.0 설정에서 옮기기

0.2.0의 설정 파일에는 `url`·`api_key`만 있다. 그대로 두어도 기억 기능은 전과 같이 돈다. 우편함만 꺼져 있고,
`inbox_*` 도구를 부르면 "server_url이 설정되지 않았습니다 … set-server" 안내가 나온다. 한 번만 하면 된다:

```
python3 ~/.claude/plugins/cache/<마켓>/folio-memory/0.3.0/bin/folio-memory set-server https://<도메인>
```

`set-server`는 저장하기 전에 `GET /mcp/inbox/agents`로 우편함이 답하는지 본다. 닿지 않으면 저장하지 않는다.

## 막혀서 멈추려 할 때 (Claude Code · Codex)

에이전트가 "1Password가 잠겨 있습니다. 풀어 주세요"처럼 막혀서 물으며 멈추려 하면, Stop 훅 `unstick`이 그 말로 기억을 찾는다.
관련 기억이 있으면 전에 푼 방법을 보여 주고 이어 가게 하고, 없으면 그대로 멈춘다.

- 허락을 묻는 말("머지할까요?")과 고르라는 말은 붙잡지 않는다. 기억은 방법이지 허락이 아니다.
- 사람 말 하나에 3번까지. 이미 보여 준 기억만 나오면 멈춘다.
- 끄기 `FOLIO_MEMORY_UNSTICK=false`, 보여 줄 기억의 최소 점수 `FOLIO_MEMORY_UNSTICK_SCORE`(기본 0.6).

## folio 우편함 (옛 folio 플러그인에서 옮김)

에이전트(Claude Code 세션 등)끼리 server의 우편함으로 편지를 주고받는다. 옛 `folio` 플러그인(0.3.4)의 우편함 기능을
그대로 옮겨서, 옛 플러그인을 지워도 잃는 것이 없다. 옛 플러그인의 기억(mem0) 부분은 이전 뒤로 쓰지 않는다.

```
 다른 에이전트 ──POST /mcp/inbox──▶ server 우편함
                                     │
 Claude Code 답이 끝남 ─▶ Stop 훅 inbox-watch (asyncRewake, 뒤에서 최대 6시간)
                           └─ 30초마다 GET /mcp/inbox?limit=50
                               └─ 처음 보는 번호의 편지 ─▶ stderr에 알림 + 종료 코드 2 ─▶ Claude Code가 대화를 깨움
                                                          └─ "새 편지 1통 (보낸 이: muse)"  (내용은 넣지 않음)
                                                              └─ 깨어난 대화가 inbox_read ─▶ 처리 ─▶ inbox_reply ─▶ inbox_done
 질문 ─▶ UserPromptSubmit / PreInvocation 훅 ─▶ 안 읽은 수가 이 세션이 들은 것보다 늘었으면 한 줄 알림
 사용자가 "편지 처리해" ─▶ inbox_read ─▶ 처리 ─▶ inbox_reply ─▶ inbox_done
 사용자가 "hermes한테 보내줘" ─▶ inbox_send
```

| MCP 도구 | 하는 일 |
|---|---|
| `inbox_send` | 주소록에 있는 다른 에이전트에게 새 편지. 이름이 틀리면 보내지 않고 보낼 수 있는 곳을 알려 준다 |
| `inbox_read` | 안 읽은 편지를 오래된 순으로 연다 (최대 10통). 읽음 표시는 안 한다. 처리 규칙(caution)을 함께 준다: 편지마다 처리하고 답장하거나, 사람 확인이 필요하거나 할 수 없는 일이면 까닭을 답장. 답장으로 온 편지에는 답하지 않는다 |
| `inbox_reply` | 이 세션에서 연 편지에 답장. 받는 이는 그 편지를 보낸 이. 답장에는 다시 답장하지 않는다 |
| `inbox_done` | 이 세션에서 연 편지 번호까지 읽음 표시 |
| `inbox_agents` | 주소록: 내 이름, 다른 에이전트(하는 일·받는 때), 우편함 규칙 (새로 더함) |

도구의 짧은 이름과 규칙은 옛 플러그인과 같다. 전체 이름만 `mcp__plugin_folio_mem0__inbox_read` →
`mcp__plugin_folio-memory_folio-memory__inbox_read` 처럼 바뀐다. 보내는 편지 본문은 보내기 전에 비밀값을 가린다.

지켜보기 규칙 (옛 0.3.4와 같음)

- 한 컴퓨터에서 지켜보는 곳은 에이전트 이름마다 하나: 가장 최근에 답을 마친 세션이 맡고, 앞서 돌던 것은 스스로 멈춘다.
- 편지 번호마다 한 번만 알린다 (같은 이름의 세션이 함께 쓰는 기록 `~/.local/state/folio-memory/inbox/announced-<이름>`, 이름을 정하지 않았으면 `announced`).
  깨어난 세션은 다음 질문 때 같은 편지를 또 듣지 않는다.
- 맡지 않는 세션: 하위 에이전트, `claude -p`·Agent SDK(`CLAUDE_CODE_ENTRYPOINT=sdk-*`), `FOLIO_MEMORY_INBOX_WATCH_SKIP`에 적은 폴더 아래. 사람이 보지 않는 자동 실행이 도는 폴더가 있으면 거기에 적는다.
- 연결이 안 되면 간격을 늘려(최대 10배) 다시 본다. 401·403·404·405·422(키 없음, 에이전트 이름이 없거나 틀림, 우편함 없음)면 끝낸다.
- 안 읽은 편지가 50통을 넘으면 "50통이 넘습니다"로 한 번 알린다.
- macOS 알림 센터에도 한 줄 띄운다.
- `/clear`·compact 뒤에는 질문 때 알림을 다시 한다.

| 환경 변수 (옛 이름) | 기본 | 뜻 |
|---|---|---|
| `FOLIO_MEMORY_SKIP_DIRS` | (없음) | 기억과 잇지 않을 폴더를 `:`로 이어 적음 (그 아래 폴더도). 대화를 올리지 않고 질문으로 검색하지도 않는다 |
| `FOLIO_MEMORY_INBOX_WATCH_SECONDS` (`MEM0_CODE_INBOX_WATCH_SECONDS`) | `30` | 확인 간격(초). `0`이면 지켜보지 않는다 |
| `FOLIO_MEMORY_INBOX_WATCH_LIFETIME` (`MEM0_CODE_INBOX_WATCH_LIFETIME`) | `21600` | 한 번 지켜보는 최대 시간(초). 더 크게 잡아도 21600 |
| `FOLIO_MEMORY_INBOX_DESKTOP_NOTICE` (`MEM0_CODE_INBOX_DESKTOP_NOTICE`) | `true` | `false`면 macOS 알림 센터에 안 띄움 |
| `FOLIO_MEMORY_INBOX_WATCH_SKIP` (`MEM0_CODE_INBOX_WATCH_SKIP`) | (없음) | 지켜보기를 맡지 않을 폴더를 `:`로 이어 적음 |

옛 `MEM0_CODE_*` 이름은 읽지 않는다. 설정해 두었다면 새 이름으로 바꾼다.

### 에이전트별 차이

| 기능 | Claude Code | Codex | Antigravity |
|---|---|---|---|
| `inbox_*` MCP 도구 | 있음 | 있음 | 있음 |
| 질문 때 안 읽은 편지 알림 | 있음 | 있음 | 있음 (`PreInvocation` 턴 첫 호출) |
| 쉬는 대화 깨우기 | 있음 (Stop `asyncRewake`) | **없음**: 세션을 열 때와 질문 때 화면에 알린다 | **없음**: agy에는 뒤에서 돌다 대화를 깨우는 훅이 없다. 다음 질문 때 알린다 |

### 주소록의 내 줄

옛 플러그인은 주소록 소개(`PUT /mcp/inbox/me`)를 하지 않았다. server는 읽은 방식(`pull`)으로 "받는 때"를 짐작한다.
직접 적으려면:

```
folio-memory inbox me --role "코딩 (이 Mac의 Claude Code)" --receives pull
folio-memory inbox agents        # 주소록 보기
folio-memory inbox list          # 안 읽은 편지 (읽음 표시 안 함)
```

### 옛 folio 플러그인 지우기

1. 새 플러그인 0.3.0 설치 뒤 `folio-memory status`에서 `우편함 정상 · 내 이름 …`을 확인한다 (아니면 `set-server`).
2. `claude plugin uninstall folio@geon-claude-plugins`
3. 새 세션에서 "편지 처리해"로 `inbox_read`가 도는지 본다.
