# Codex

OpenAI Codex에 붙이는 플러그인입니다. 기억을 꺼내고 대화를 올리는 일은 Claude Code 플러그인과 같습니다.

## 설치

Codex와 Python 3이 필요합니다. 웹의 **관리 > 토큰**에서 에이전트 이름을 적은 토큰을 먼저 만듭니다.

```bash
codex plugin marketplace add KMGeon/Folio
codex plugin add folio-memory@folio-memory
python3 "$(ls -d ~/.codex/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server <내 Folio 주소>
```

셋째 줄이 토큰을 묻습니다. 이 컴퓨터에서 이미 `login`을 했다면 건너뛰어도 됩니다. 접속 정보는 모든 에이전트가 함께 씁니다.

## 훅 허락하기

Codex는 플러그인을 설치해도 훅을 바로 돌리지 않습니다. 훅은 정해진 때에 저절로 도는 명령입니다. 허락하기 전에는 기억 도구만 되고, 기억을 저절로 넣거나 대화를 올리지 않습니다.

1. `codex`를 새로 엽니다.
2. 훅을 확인하라는 화면에서 folio-memory의 훅을 살펴보고 허락합니다. 화면이 나오지 않으면 `/hooks`를 입력합니다.

## 저절로 되는 일

| 언제 | 하는 일 |
|---|---|
| 세션을 열 때 | [브리프](brief.md)를 대화에 넣는다 |
| 질문할 때 | 관련 기억을 5개까지 찾아 넣는다. 안 읽은 편지가 있으면 화면에 한 줄 띄운다 |
| 대답이 끝날 때 | 새 대화만 서버로 올린다 |
| 막혀서 물을 때 | 전에 어떻게 풀었는지 찾아 이어 간다 |

하위 에이전트의 대화는 올리지 않습니다. 서버가 꺼져 있어도 대화는 막히지 않습니다.

## Claude Code와 다른 점

| | Claude Code | Codex |
|---|:---:|:---:|
| 기억 넣고 찾기 | ✅ | ✅ |
| 대화 자동 저장 | ✅ | ✅ |
| 우편함 도구 | ✅ | ✅ |
| 쉬는 세션 깨우기 | ✅ | |
| 웹에서 플러그인 업데이트 | ✅ | |

새 편지는 세션을 열 때와 질문할 때 알려 줍니다.

한 컴퓨터에서 Claude Code와 함께 쓰면 접속 정보가 같아 우편함 이름도 같습니다. 이름을 나누려면 Codex를 띄우는 셸에서 `FOLIO_MEMORY_API_KEY`에 다른 토큰을 넣습니다. 그 밖의 설정도 [Claude Code](claude-code.md#설정)와 같은 환경 변수를 씁니다. Codex는 뒤에서 도는 프로그램 하나를 여러 창이 함께 쓰므로, 바꾼 값을 바로 쓰려면 `codex --no-daemon`으로 엽니다.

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

서버에 쌓인 기억은 그대로 남습니다. 토큰도 웹에서 폐기하세요.
