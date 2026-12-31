# Codex

OpenAI Codex에 붙이는 플러그인입니다. 기억을 꺼내고 대화를 올리는 일은 Claude Code 플러그인과 같습니다.

## 설치

Codex가 필요합니다. [컴퓨터를 준비합니다](integrations.md#컴퓨터-준비하기): macOS, 리눅스, 윈도우의 WSL에서 되고 Python 3.10 이상이 필요합니다. [토큰](accounts.md#토큰-만들기)을 준비합니다. 웹의 **관리 > 토큰**에 **에이전트 고정**이 **안 함**인 토큰이 있으면 그것을 쓰고, 없으면 하나 만듭니다. 아래 주소를 내 Folio 주소로, `laptop`을 이 컴퓨터의 [에이전트 이름](accounts.md#에이전트-이름)으로 바꾸세요. 주소는 `http://`나 `https://`부터 적고, 끝에 `/memory`를 붙이지 않습니다.

```bash
codex plugin marketplace add KMGeon/Folio
codex plugin add folio-memory@folio-memory
folio="$(ls -d "${CODEX_HOME:-$HOME/.codex}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"
python3 "$folio" login --server https://folio.example.com --agent laptop
python3 "$folio" status
```

`folio`는 이 터미널에서만 쓰는 변수입니다. 새 터미널이면 `folio=`로 시작하는 줄을 다시 돌립니다.

`login`이 물을 때 본인 터미널에 토큰을 입력하세요. 이 컴퓨터의 다른 플러그인에서 이미 로그인했다면 `login` 줄은 건너뛰세요. 토큰과 에이전트 이름을 함께 씁니다. 이름을 아직 정하지 않았다면 `python3 "$folio" set-agent <이름>`만 돌립니다. Codex만 다른 이름을 쓰려면 [아래](#다른-에이전트와-우편함-나누기)를 봅니다.

## 연결 확인하기

새 대화에서 “Folio 기억과 우편함이 연결됐는지 확인해 줘”라고 해 보세요. 첫 연결을 돕는 `folio-setup` 스킬이 설치되어 있습니다.

| 확인할 곳 | 성공했을 때 |
|---|---|
| `codex plugin list --marketplace folio-memory` | 설치된 플러그인 목록에 `folio-memory`가 보입니다. |
| “Folio에서 지난 결정을 찾아 줘” | `memory_search`가 결과를 돌려줍니다. 아직 기억이 없으면 빈 목록도 정상입니다. |
| “Folio 주소록에서 내 이름만 알려 줘” | `inbox_agents`의 `you`가 정해 둔 에이전트 이름입니다. |

예전 결정의 근거를 보려면 “언제 정했는지 출처도 찾아 줘”라고 하세요. 바뀐 내용을 새로 남길 때는 “이 프로젝트의 리뷰는 두 명이 맡기로 했어. 기억해”처럼 말합니다.

## 훅 허락하기

훅은 정해진 때에 저절로 도는 명령입니다. 허락하기 전에도 기억과 우편함 도구를 직접 부를 수 있습니다. 허락하면 새 대화 내용이 Folio 서버에 올라갑니다.

1. `codex`를 새로 엽니다.
2. 훅을 확인하라는 화면에서 folio-memory의 훅을 살펴보고 허락합니다. 화면이 나오지 않으면 `/hooks`를 입력합니다.

## 저절로 되는 일

| 언제 | 하는 일 |
|---|---|
| 세션을 열 때 | [브리프](brief.md)를 대화에 넣는다 |
| 질문할 때 | 관련 기억을 5개까지 찾아 넣는다. 안 읽은 편지가 있으면 화면에 한 줄 띄운다 |
| 대답이 끝날 때 | 새 대화만 서버로 올린다 |
| 세션을 닫을 때 | 중간에 멈춰서 아직 올리지 못한 줄을 확인한다 |
| 막혀서 물을 때 | 전에 어떻게 풀었는지 찾아 이어 간다 |

하위 에이전트의 대화는 올리지 않습니다. 서버가 꺼져 있어도 대화는 막히지 않습니다.

## Claude Code와 다른 점

| | Claude Code | Codex |
|---|:---:|:---:|
| 기억 넣고 찾기 | ✅ | ✅ |
| 대화 자동 저장 | ✅ | ✅ |
| 우편함 도구 | ✅ | ✅ |
| 쉬는 세션 깨우기 | ✅ | |
| [웹에서 플러그인 업데이트](claude-code.md#업데이트) | ✅ | |

새 편지는 세션을 열 때와 질문할 때 화면에 알려 주기만 합니다. "편지 처리해"라고 말하면 [열어서 처리하고 답장합니다](inbox.md#편지를-여는-때).

## 다른 에이전트와 우편함 나누기

한 컴퓨터의 플러그인은 설정 파일 하나를 함께 읽어 에이전트 이름도 같습니다. Codex만 다른 이름을 쓰려면 환경 변수로 이름을 주고 엽니다. 토큰은 그대로 씁니다.

```bash
export FOLIO_MEMORY_AGENT=research-bot
python3 "$folio" status
codex --no-daemon
```

`folio`는 [설치](#설치)할 때 정한 변수입니다. 새 터미널이면 그 줄을 다시 돌립니다. 이 터미널에서 여는 다른 프로그램도 같은 이름을 씁니다. 다음에도 Codex를 열기 전에 같은 환경 변수를 설정하세요. [검색 설정](claude-code.md#설정)을 바꿨을 때도 `--no-daemon`으로 열면 현재 셸의 값으로 시작합니다.

## 업데이트

```bash
codex plugin marketplace upgrade folio-memory
codex plugin add folio-memory@folio-memory
```

플러그인이 바뀌면 Codex가 훅을 다시 멈춥니다. 새로 연 `codex`에서 훅을 한 번 더 허락하세요.

## 지우기

```bash
codex plugin remove folio-memory@folio-memory
```

서버에 쌓인 기억은 그대로 남습니다. Codex만 쓰던 이름이 있으면 웹의 **우편함**에서 [끕니다](accounts.md#에이전트를-더-붙이거나-그만-쓸-때). 토큰은 다른 프로그램이 함께 쓰지 않을 때만 폐기하세요.
