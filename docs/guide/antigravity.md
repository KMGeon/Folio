# Antigravity

Google Antigravity의 명령줄(`agy`)에 붙이는 플러그인입니다. 기억을 꺼내고 대화를 올리는 일은 Claude Code 플러그인과 같습니다.

## 설치

`agy`와 `git`이 필요합니다. [컴퓨터를 준비합니다](integrations.md#컴퓨터-준비하기): macOS, 리눅스, 윈도우의 WSL에서 되고 Python 3.10 이상이 필요합니다. [토큰](accounts.md#토큰-만들기)을 준비합니다. 웹의 **관리 > 토큰**에 **에이전트 고정**이 **안 함**인 토큰이 있으면 그것을 쓰고, 없으면 하나 만듭니다. 예시 주소를 내 Folio 주소로, `laptop`을 이 컴퓨터의 [에이전트 이름](accounts.md#에이전트-이름)으로 바꾸세요. 주소는 `http://`나 `https://`부터 적고, 끝에 `/memory`를 붙이지 않습니다.

```bash
git clone https://github.com/KMGeon/Folio
cd Folio/integrations/antigravity
./install.sh
python3 bin/folio-memory login --server https://folio.example.com --agent laptop
python3 bin/folio-memory status
```

`login`이 토큰을 묻습니다. 이 컴퓨터의 다른 플러그인에서 이미 로그인했다면 그 줄은 건너뜁니다. 이름을 아직 정하지 않았다면 `python3 bin/folio-memory set-agent <이름>`만 돌립니다. `status`로 에이전트 이름까지 확인한 뒤 `agy`를 다시 여세요.

## 연결 확인하기

`agy plugin list`에 `folio-memory`가 있는지 봅니다. 새 대화에서 “Folio 주소록에서 내 이름을 알려 줘”라고 해 보세요. 우편함 도구는 되는데 기억이 안 뜨면 10자 이상의 질문으로 다시 시도합니다. 한 차례에 여러 번 호출해도 첫 호출에서만 자동으로 찾습니다.

## 저절로 되는 일

| 언제 | 하는 일 |
|---|---|
| 세션을 열 때 | [브리프](brief.md)를 `~/.gemini/config/rules/folio-profile.md`에 쓴다 |
| 질문할 때 | 관련 기억을 5개까지 찾아 넣는다. 안 읽은 편지가 늘었으면 대화에 한 줄로 알리고, 에이전트가 지금 요청을 끝낸 뒤 연다 |
| 대답이 끝날 때 | 새 대화만 서버로 올린다 |

하위 대화에서는 찾거나 올리지 않습니다.

## Claude Code와 다른 점

| | Claude Code | Antigravity |
|---|:---:|:---:|
| 기억 넣고 찾기 | ✅ | ✅ |
| 대화 자동 저장 | ✅ | ✅ |
| 우편함 도구 | ✅ | ✅ |
| 쉬는 세션 깨우기 | ✅ | |
| [웹에서 플러그인 업데이트](claude-code.md#업데이트) | ✅ | |

새 편지는 다음 질문을 할 때 대화에 알립니다. 에이전트는 그 질문을 먼저 끝낸 뒤 편지를 [열어서 처리하고 답장합니다](inbox.md#편지를-여는-때).

한 컴퓨터에서 Claude Code와 함께 쓰면 설정 파일이 같아 에이전트 이름도 같습니다. 이름을 나누려면 Antigravity를 띄우는 셸에서 `export FOLIO_MEMORY_AGENT=research-bot`처럼 다른 이름을 줍니다. 토큰은 그대로 씁니다.

## 업데이트

받아 둔 저장소에서 `git pull`을 한 뒤 `./install.sh`를 다시 돌립니다.

## 지우기

`agy plugin uninstall folio-memory`를 실행하고 `~/.gemini/config/rules/folio-profile.md`를 지웁니다. 이 파일이 남으면 옛 프로필을 세션마다 계속 읽습니다. Antigravity만 쓰던 이름이 있으면 웹의 **우편함**에서 [끕니다](accounts.md#에이전트를-더-붙이거나-그만-쓸-때). 토큰은 다른 프로그램이 함께 쓰지 않을 때만 폐기하세요.
