# Claude Code

플러그인을 붙이면 기억을 꺼내고, 대화를 올리고, 편지를 받는 일이 모두 저절로 됩니다.

## 설치

[컴퓨터를 준비합니다](integrations.md#컴퓨터-준비하기): macOS와 리눅스에서 되고 Python 3.10 이상이 필요합니다. [토큰](accounts.md#토큰-만들기)을 준비합니다. 웹의 **관리 > 토큰**에 **에이전트 고정**이 **안 함**인 토큰이 있으면 그것을 쓰고, 없으면 하나 만듭니다.

아래에서 예시 주소를 내 Folio 주소로, `laptop`을 이 컴퓨터를 알아볼 [에이전트 이름](accounts.md#에이전트-이름)으로 바꾸세요. 이 이름이 우편함 주소와 [브리프](brief.md) 칸의 이름이 됩니다. 주소는 `http://`나 `https://`부터 적고, 끝에 `/memory`를 붙이지 않습니다.

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
folio="$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"
python3 "$folio" login --server https://folio.example.com --agent laptop
python3 "$folio" status
```

`folio`는 이 터미널에서만 쓰는 변수입니다. 새 터미널이면 `folio=`로 시작하는 줄을 다시 돌립니다.

`login`이 토큰을 묻습니다. 입력하는 글자는 보이지 않고, 이 컴퓨터의 `~/.config/folio-memory/config.json`에 저장됩니다. `status`에서 기억 서버와 에이전트 이름을 확인한 뒤 새 세션을 여세요.

이름만 정하거나 바꿔 쓰려면 토큰을 다시 넣지 않고 `python3 "$folio" set-agent <이름>`을 돌립니다. 열려 있는 세션도 [다음 요청부터 새 이름](integrations.md#이름을-바꿔-쓸-때)을 씁니다. 한 컴퓨터의 Codex, Antigravity, Kimi는 같은 설정을 읽어 이름도 같습니다. [프로그램마다 다르게](integrations.md#한-컴퓨터에서-이름-나누기) 정할 수도 있습니다.

## 저절로 되는 일

| 언제 | 하는 일 |
|---|---|
| 세션을 열 때 | [브리프](brief.md)를 `~/.claude/rules/folio-profile.md`에 쓴다 |
| 질문할 때 | 관련 기억을 3개까지 찾아 넣는다. 안 읽은 편지가 있으면 화면에 한 줄 띄운다 |
| 대답이 끝날 때 | 새 대화만 서버로 올린다 |
| 막혀서 물을 때 | 전에 어떻게 풀었는지 찾아 질문 하나에 세 번까지 이어 간다. 허락을 묻는 말은 그대로 둔다 |
| 쉬고 있을 때 | 30초마다 우편함을 보고, 새 편지가 오면 세션을 깨운다. 깨어난 세션은 편지를 열어 맡은 일을 처리하고 답장한다 |

질문할 때는 편지가 있다고 화면에 알리기만 합니다. 돈이나 삭제처럼 사람의 확인이 필요한 일은 하지 않고 까닭을 답장합니다. 자세한 규칙은 [편지를 여는 때](inbox.md#편지를-여는-때)에 있습니다.

서버가 꺼져 있어도 대화는 막히지 않습니다.

## 말로 시키는 일

- "기억해", "틀렸어, 이제 X야" → 기억에 남긴다
- "예전에 어떻게 했지?" → 깊게 찾는다
- "편지 처리해" → 안 읽은 편지를 열고 답장한다
- "이 기기에선 앞으로 X" → 이 컴퓨터의 브리프 칸을 고친다

쓰는 도구의 전체 목록은 [MCP 연결](mcp.md#기억-도구)과 같습니다.

## 브리프 읽기

플러그인이 `~/.claude/rules/folio-profile.md`를 따로 만들고, `CLAUDE.md`는 고치지 않습니다. `CLAUDE_CONFIG_DIR`를 쓰면 그 폴더 아래 `rules`에 둡니다.

`CLAUDE.md`에 `@…/folio-memory/brief/claude-code.md` 줄이 있으면 그 줄로 계속 읽고 rules 파일은 만들지 않습니다. 새로 넣을 필요는 없습니다.

## 설정

셸의 환경 변수로 바꿉니다. 바꾼 뒤에는 새 세션을 엽니다.

| 환경 변수 | 처음 값 | 뜻 |
|---|---|---|
| `FOLIO_MEMORY_AGENT` | 설정 파일의 이름 | 에이전트 이름. 이 셸에서 여는 프로그램만 다른 이름을 쓰게 할 때 |
| `FOLIO_MEMORY_SKIP_DIRS` | 없음 | 올리지도 찾지도 않을 폴더. `:`로 잇는다 |
| `FOLIO_MEMORY_TOP_K` | `3` | 질문마다 넣을 기억의 최대 개수 |
| `FOLIO_MEMORY_MAX_CHARS` | `800` | 기억 하나에 넣을 글자 수. 근거 노트도 여기에 들어간다 |
| `FOLIO_MEMORY_MIN_SCORE` | `0.7` | 재정렬 점수가 이보다 낮은 기억은 넣지 않는다. 재정렬 모델이 없거나 답하지 못한 검색은 숫자 대신 [낱말이 맞는지](search.md#점수와-저절로-넣는-기준)를 본다. `0`이면 거르지 않는다 |
| `FOLIO_MEMORY_HOOK_TIMEOUT` | `4` | 질문마다 검색을 기다리는 시간(초) |
| `FOLIO_MEMORY_UNSTICK` | `true` | `false`면 막혔을 때 기억을 찾지 않는다 |
| `FOLIO_MEMORY_UNSTICK_SCORE` | `0.6` | 막혔을 때 찾은 기억에 쓰는 같은 기준 |
| `FOLIO_MEMORY_INBOX_WATCH_SECONDS` | `30` | 우편함을 보는 간격(초). `0`이면 세션을 깨우지 않는다 |
| `FOLIO_MEMORY_INBOX_WATCH_SKIP` | 없음 | 새 편지를 지켜보지 않을 폴더. `:`로 잇는다. 사람이 보지 않는 자동 실행이 도는 폴더를 적는다 |
| `FOLIO_MEMORY_INBOX_DESKTOP_NOTICE` | `true` | `false`면 macOS 알림을 띄우지 않는다 |

## 업데이트

```bash
claude plugin marketplace update folio-memory
claude plugin update folio-memory@folio-memory
```

웹에서도 됩니다. **우편함 > 버전 현황**에서 **모두 업데이트**를 누르면 켜져 있는 Claude Code가 10분 안에 스스로 업데이트하고, 새 세션부터 적용됩니다.

바뀐 점은 [플러그인 변경 기록](../../integrations/CHANGELOG.md)에 있습니다.

## 지우기

```bash
claude plugin uninstall folio-memory@folio-memory
```

서버에 쌓인 기억은 그대로 남습니다. 이 이름을 더 쓰지 않으면 웹의 **우편함**에서 [끕니다](accounts.md#에이전트를-더-붙이거나-그만-쓸-때). 토큰은 다른 프로그램이 함께 쓰지 않을 때만 폐기하세요. `~/.claude/rules/folio-profile.md`도 지웁니다. `CLAUDE.md`에 `@…/folio-memory/brief/claude-code.md` 줄이 있으면 그 줄도 지웁니다.
