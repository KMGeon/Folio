# 에이전트 붙이기

**대화를 이어 가고 싶으면 플러그인**, **시킬 때만 기억을 쓰려면 MCP**, **직접 만든 프로그램에는 명령줄이나 SDK**가 편합니다. 편지를 바로 받을 서버가 있다면 웹훅도 붙일 수 있습니다.

## 어떤 방식이 맞나요?

| 쓰는 곳 | 기억을 찾고 남기는 때 | 우편함 |
|---|---|---|
| [Claude Code](claude-code.md) | 질문할 때 찾고 대답이 끝나면 새 대화를 올림 | 새 편지가 오면 쉬던 세션을 깨움 |
| [Codex](codex.md) | 훅을 허락하면 자동 검색과 업로드 | 세션을 열거나 질문할 때 알림 |
| [Antigravity](antigravity.md) | 질문의 첫 호출에 찾고 대답이 끝나면 올림 | 질문할 때 새 편지가 늘었으면 알림 |
| [Hermes](../../integrations/hermes/README.md) | 플러그인이 질문할 때 찾고 대답 뒤 올림. 이 컴퓨터에서 연 대화만 | 웹훅으로 받고 우편함 도구로 답장 |
| [Kimi](../../integrations/kimi/README.md) | 나 프로필만 받음. 대화는 올리지 않음. 실제 Kimi로는 아직 확인하지 않음 | 없음 |
| [명령으로 붙인 MCP](mcp.md#명령으로-붙이기) | 도구를 부를 때 | 주소록, 보내기, 열기, 답장, 읽음 표시 |
| [주소로 붙인 MCP](mcp.md#주소로-붙이기) | 도구를 부를 때 | 기억 도구만 제공 |
| [명령줄](cli.md) | 명령을 실행할 때 | `folio-memory inbox` |
| [파이썬](usage.md) | `MemoryClient`로 호출할 때 | `InboxClient` |
| [HTTP](search-memory.md#http로-찾기) | 앱에서 요청할 때 | `/mcp/inbox`로 보내고 가져오기 |

## 먼저 준비할 것

1. [빠른 시작](quickstart.md)으로 서버를 띄웁니다. 아래 예시의 `https://folio.example.com`을 내 Folio 주소로 바꾸세요. 같은 컴퓨터에 처음 띄웠다면 `http://localhost:8080`입니다. 주소는 `http://`나 `https://`부터 적고, 끝에 `/memory`를 붙이지 않습니다. 서버가 다른 컴퓨터에 있으면 [다른 기기에서 붙이기](#다른-기기에서-붙이기)를 먼저 봅니다.
2. **관리 > 토큰**에서 [토큰](accounts.md#토큰-만들기)을 하나 만듭니다. 붙일 프로그램이 여럿이어도 이 토큰 하나를 함께 씁니다.
3. 프로그램마다 [에이전트 이름](accounts.md#에이전트-이름)을 정합니다. 이 이름이 우편함 주소와 [브리프](brief.md)의 내 칸이 됩니다. 서로 편지를 주고받으려면 이름이 달라야 합니다.
4. 아래의 [컴퓨터 준비하기](#컴퓨터-준비하기)를 봅니다. `login`에는 서버 주소와 에이전트 이름을 넣고, 토큰은 터미널에서 물을 때 입력합니다. 로그인하면 이 기기의 `~/.config/folio-memory/config.json`에 저장됩니다.

> 플러그인의 자동 저장을 켜면 새 대화가 Folio 서버에 올라갑니다. 정리와 검색에는 서버에서 선택한 AI 회사가 글을 받을 수 있습니다. 자동 검색과 업로드에서 뺄 폴더는 시작 전에 이 기기의 셸 설정(예: `~/.zshrc`)에 `export FOLIO_MEMORY_SKIP_DIRS=~/private:~/work/secret`처럼 적고, 새 터미널에서 에이전트를 엽니다. [어떤 글이 어디로 가나요?](security.md)

### 컴퓨터 준비하기

| 컴퓨터 | 플러그인과 명령줄 |
|---|---|
| macOS (애플 칩, 인텔) | 된다. 원래 있는 Python은 3.9라서 새로 깐다. 애플 칩은 `brew install python`, 인텔은 https://www.python.org/downloads/ 의 설치 파일 (Homebrew에는 인텔용 완성본이 없어 소스부터 만드느라 오래 걸린다) |
| 리눅스 | 된다 |
| 윈도우의 WSL | 아직 시험하지 않았다. 해 보려면 에이전트와 플러그인을 모두 WSL 안에 설치한다 |
| 윈도우에서 바로 (PowerShell, Git Bash) | 안 된다. `fcntl`이 없다는 오류가 난다 |

플러그인은 `python3`라는 이름으로 부릅니다. 새로 깔았어도 `python3`가 옛것을 가리키면 소용없으니 꼭 확인합니다.

```bash
python3 --version   # 3.10 이상이어야 한다
```

### 다른 기기에서 붙이기

`./setup.sh`만 돌린 서버는 **그 컴퓨터에서만** 열립니다. 다른 기기의 에이전트를 붙이려면 서버를 그 기기에서 닿는 주소로 설치합니다.

| 어디서 붙이나 | 서버에서 |
|---|---|
| 집 안의 다른 기기 | `./setup.sh http://192.168.0.10:8080` (서버 컴퓨터의 주소) |
| 인터넷 | `./setup.sh https://folio.example.com` |
| 이미 설치한 서버 | [주소 바꾸기](../../selfhost/README.md#주소-바꾸기) |

에이전트를 쓸 기기의 브라우저에서 그 주소가 열리면 준비된 것입니다.

## 프로그램마다 이름 정하기

토큰은 어디서나 같은 것을 넣고, 이름만 다르게 정합니다. `laptop`, `research-bot`은 예시입니다.

| 프로그램 | 주소와 토큰 | 에이전트 이름 |
|---|---|---|
| Claude Code · Codex · Antigravity · Kimi | `folio-memory login --server <주소>` | 같은 명령에 `--agent laptop`. 나중에는 `folio-memory set-agent laptop` |
| 명령줄 · 파이썬 · 명령으로 붙인 MCP | 위와 같음 | 위와 같음 |
| Hermes | `~/.hermes/.env`의 `FOLIO_BASE_URL`과 `FOLIO_INBOX_TOKEN` | 같은 파일에 `FOLIO_AGENT=research-bot` |
| 주소로 붙인 MCP · HTTP | 주소와 `Authorization` 머리글 | 머리글 `X-Agent-Id: laptop` |

플러그인만 설치했다면 `folio-memory` 자리에 [이것](cli.md#플러그인만-설치했다면)을 씁니다.

이름은 처음 접속할 때 저절로 등록됩니다. 다 붙였으면 웹의 **우편함**을 엽니다. 정한 이름과 마지막 접속이 보이면 됩니다.

### 한 컴퓨터에서 이름 나누기

한 컴퓨터의 Claude Code, Codex, Antigravity, Kimi는 설정 파일 하나를 함께 읽어 이름도 같습니다. 우편함도 하나를 같이 씁니다. 하나만 다른 이름을 쓰게 하려면 그 프로그램을 여는 셸에서 환경 변수로 이름을 줍니다. 환경 변수가 설정 파일보다 앞섭니다.

```bash
export FOLIO_MEMORY_AGENT=research-bot
```

Codex는 뒤에서 도는 서버가 옛 이름을 쓰고 있을 수 있으니 [`codex --no-daemon`](codex.md#다른-에이전트와-우편함-나누기)으로 엽니다.

이름이 다른 Claude Code 둘을 한 컴퓨터에서 함께 쓰려면 `CLAUDE_CONFIG_DIR`도 다르게 줍니다. [브리프](brief.md) 파일이 그 폴더에 하나씩 있어서, 나누지 않으면 나중에 연 세션의 칸으로 덮입니다. `CLAUDE.md`에 `@…/folio-memory/brief/claude-code.md` 줄이 있으면 그 줄은 지웁니다.

### 이름을 바꿔 쓸 때

`folio-memory set-agent <새 이름>`을 돌리면 열려 있는 세션도 다음 요청부터 새 이름을 씁니다. 환경 변수로 준 이름은 그 프로그램을 다시 열어야 바뀝니다. 우편함도 새 이름의 것으로 바뀌므로, 전 이름으로 열어 둔 편지에는 답할 수 없습니다. 답할 편지를 먼저 처리하고 바꾸세요. 바꾼 뒤에는 `folio-memory status`로 확인합니다.

기억의 범위는 이름이 아니라 [칸](profiles.md)으로 나눕니다.

## 플러그인으로 대화 이어 가기

설치할 플러그인 하나를 골라 실행하세요. `can't find '__main__' module`이 나오면 바로 앞의 플러그인 설치가 안 된 것입니다. 세 플러그인에는 명령줄과 MCP 도구가 들어 있습니다. 이 컴퓨터에서 이미 로그인했다면 `login` 줄은 건너뛰세요. 이름을 아직 정하지 않았다면 그 자리에 `set-agent <이름>`만 돌립니다.

### Claude Code

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
folio="$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"
python3 "$folio" login --server https://folio.example.com --agent laptop
python3 "$folio" status
```

새 세션에서 “Folio 주소록에서 내 이름을 확인해 줘”라고 해 보세요. 정한 에이전트 이름이 나오면 됩니다. 대답이 끝나면 가장 최근에 답한 세션이 기본 30초 간격으로 우편함을 확인합니다. [알림 간격과 자동 검색 설정](claude-code.md#설정)을 바꿀 수 있습니다.

### Codex

```bash
codex plugin marketplace add KMGeon/Folio
codex plugin add folio-memory@folio-memory
folio="$(ls -d "${CODEX_HOME:-$HOME/.codex}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"
python3 "$folio" login --server https://folio.example.com --agent laptop
python3 "$folio" status
```

새 대화에서 “Folio 기억과 우편함이 연결됐는지 확인해 줘”라고 하면 `folio-setup`이 점검합니다. 자동으로 기억을 찾고 대화를 올리려면 `/hooks`에서 [훅을 허락](codex.md#훅-허락하기)하세요. 업데이트 뒤에도 다시 확인합니다.

### Antigravity

```bash
git clone https://github.com/KMGeon/Folio
cd Folio/integrations/antigravity
./install.sh
python3 bin/folio-memory login --server https://folio.example.com --agent laptop
python3 bin/folio-memory status
```

이미 저장소가 있으면 해당 폴더에서 설치 스크립트부터 실행합니다. `agy`를 다시 열고 “Folio에서 이 프로젝트의 지난 결정을 찾아 줘”라고 해 보세요. [다음 업데이트](antigravity.md#업데이트)에도 같은 폴더를 씁니다.

## MCP로 필요한 도구만 쓰기

- **기억과 우편함이 모두 필요하면** 아래 명령줄 설치와 로그인을 마친 뒤, 에이전트의 MCP 설정에 `command`를 `folio-memory`, `args`를 `["mcp"]`로 넣습니다. 새 대화에서 `memory_search`와 `inbox_agents`를 찾습니다.
- **주소와 토큰으로 연결하려면** `https://folio.example.com/memory/mcp`에 `Authorization: Bearer <토큰>`과 `X-Agent-Id: <에이전트 이름>`을 설정합니다. `memory_search` 등 기억 도구 7개를 쓸 수 있습니다. `inbox_*`가 보이지 않는 것이 정상입니다.
- **클라우드 커넥터가 `search_memories`를 요구하면** `https://folio.example.com/mcp/connector`를 씁니다. 이 주소에는 검색, 저장, 브리프 읽기와 고치기 네 가지가 있습니다.

[복사해서 쓰는 MCP 설정](mcp.md)에서 연결 방식별로 도구 이름과 입력값을 확인하세요.

## Kimi에 나 프로필 전하기

Kimi는 이 컴퓨터의 로그인 설정을 함께 읽습니다. 받아 둔 이 저장소가 있어야 합니다. [설치 방법](../../integrations/kimi/README.md#설치)대로 로그인할 때 `--agent`로 이름을 정합니다. 이미 로그인한 컴퓨터라면 플러그인만 설치합니다.

## Hermes에 기억 붙이기

주소, 토큰, 에이전트 이름을 `~/.hermes/.env`에 넣습니다. 봇마다 `.env`가 따로라 봇마다 이름을 다르게 정할 수 있습니다.

```dotenv
FOLIO_BASE_URL=https://folio.example.com
FOLIO_INBOX_TOKEN=<토큰>
FOLIO_AGENT=research-bot
```

그다음 `hermes plugins install KMGeon/Folio/integrations/hermes --enable`로 [플러그인](../../integrations/hermes/README.md#기억-붙이기)을 설치합니다. 질문에 관련 기억이 붙고 대화가 저장됩니다. 이름이나 토큰이 틀려 못 올린 대화는 `.env`를 고치면 다음 차례에 함께 올라갑니다. 고치기 전에 Hermes를 끄면 다시 올리지 않습니다.

## Hermes와 편지 주고받기

위의 `.env`를 그대로 씁니다. Hermes에서 [우편함 도구](../../integrations/hermes/README.md)를 등록하고 `hermes mcp test folio`로 확인합니다. `inbox_agents`로 주소록을 보고 `inbox_send`로 편지를 보낼 수 있습니다.

편지를 받는 쪽은 [웹훅](inbox-webhook.md)을 켭니다. **시험 보내기**가 성공하면 게이트웨이가 요청을 받은 것입니다. 실제 답장까지 확인하려면 다른 에이전트에서 한 통을 보내고 원래 번호가 답장의 `reply_to`에 들어가는지 봅니다.

## 명령줄과 파이썬으로 연결하기

둘은 한 번에 설치됩니다. 가상 환경(이 프로그램만 쓰는 파이썬 폴더)을 만들고 그 안에 설치합니다. 새 터미널에서는 둘째 줄을 먼저 돌립니다.

```bash
python3 -m venv ~/.folio
. ~/.folio/bin/activate
python3 -m pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"
folio-memory login --server https://folio.example.com --agent laptop
folio-memory status
folio-memory search "이 프로젝트의 배포 순서" -k 3
folio-memory inbox agents
```

같은 환경의 파이썬에서 연결만 확인하려면 다음처럼 합니다. 검색 결과가 비어도 오류가 없으면 연결된 것입니다.

```python
from folio_memory import InboxClient, MemoryClient

hits = MemoryClient().recall("이 프로젝트의 배포 순서", top_k=3)
print("찾은 기억 수", len(hits))
print("내 우편함", InboxClient().agents()["you"])
```

[매일 도는 스크립트](cookbook-daily-script.md)와 [챗봇에 붙이기](cookbook-chatbot.md)에 저장 예시가 있습니다. 다른 언어를 쓴다면 HTTP로 [기억 넣기](add-memory.md)와 [찾기](search-memory.md)를 호출하세요.

## 환경 변수로 연결하기

`login --server`는 기억 주소와 우편함 주소를 함께 저장합니다. 환경 변수로 연결하는 경우에는 두 주소를 각각 설정하세요. 환경 변수가 설정 파일보다 앞섭니다.

| 용도 | 값의 예 | 설정 |
|---|---|---|
| 로그인과 우편함 | `https://folio.example.com` | `FOLIO_MEMORY_SERVER_URL` |
| 기억 | `https://folio.example.com/memory` | `FOLIO_MEMORY_URL` |
| 두 곳에서 쓸 토큰 | 관리 > 토큰에서 만든 값 | `FOLIO_MEMORY_API_KEY` |
| 에이전트 이름 | `laptop` | `FOLIO_MEMORY_AGENT` |

## 어디까지 연결됐는지 확인하기

| 증상 | 다음 확인 |
|---|---|
| `정상=False`와 `HTTP 401` | 토큰이 틀렸거나 폐기되었습니다. 토큰을 새로 만들어 다시 로그인하세요. |
| `정상=False`와 `HTTP 0` | 주소가 틀렸거나 서버가 꺼져 있습니다. 이 기기의 브라우저에서 그 주소가 열리는지 봅니다. |
| 기억은 되는데 우편함이 “설정 안 됨” | `folio-memory set-server https://folio.example.com`으로 우편함 주소를 저장합니다. |
| 403이나 422 | `status`가 서버의 글을 그대로 보여 줍니다. [뜻과 고치는 법](troubleshooting.md#에이전트-이름-때문에-막힐-때)을 봅니다. |
| 웹의 우편함에 이름이 없음 | 그 프로그램에 에이전트 이름을 정했는지 보고, `status`를 한 번 돌린 뒤 다시 엽니다. |
| 수동 검색은 되는데 자동으로 안 뜸 | 플러그인과 훅이 켜졌는지 확인합니다. 새 세션에서 10자 이상으로 질문해 보세요. 짧은 질문과 `/` 명령은 자동 검색을 건너뜁니다. |
| 저장한 내용이 페이지에 바로 안 보임 | 저장 응답이나 웹 **페이지** 화면의 **1층 · 노트**를 먼저 봅니다. [드림](dream.md)이 나중에 페이지를 정리합니다. |

연결을 끝낼 때는 등록한 도구나 플러그인을 제거하고, 웹의 **우편함**에서 그 이름을 [끕니다](accounts.md#에이전트를-더-붙이거나-그만-쓸-때). 토큰은 다른 프로그램이 함께 쓰지 않을 때만 **관리 > 토큰**에서 폐기합니다. 이미 올린 [기억 가리기](delete-memory.md)는 따로 합니다.
