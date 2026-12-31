# 명령줄

터미널과 스크립트에서 기억을 넣고 찾는 `folio-memory` 명령입니다. [컴퓨터를 준비합니다](integrations.md#컴퓨터-준비하기): macOS, 리눅스, 윈도우의 WSL에서 되고 Python 3.10 이상이 필요합니다.

## 설치

```bash
python3 -m venv ~/.folio
. ~/.folio/bin/activate
python3 -m pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"
folio-memory login --server http://localhost:8080 --agent laptop
folio-memory status
```

앞의 두 줄은 가상 환경(이 명령만 쓰는 파이썬 폴더)을 만들고 켭니다. macOS의 Homebrew 파이썬과 요즘 리눅스는 가상 환경 밖에서 `pip`로 설치하는 것을 `externally-managed-environment` 오류로 막기 때문입니다. 새 터미널에서는 둘째 줄을 먼저 돌립니다. 우분투와 데비안에서 첫 줄이 실패하면 `sudo apt install python3-venv`를 먼저 합니다.

가상 환경을 켜지 않고 부르거나 다른 프로그램의 설정에 적을 때는 전체 경로 `~/.folio/bin/folio-memory`를 씁니다. 설정 파일에서는 `~` 대신 홈 폴더의 전체 경로를 적습니다.

`login`이 토큰을 묻습니다. 주소는 `http://`나 `https://`부터 적습니다. 토큰은 웹의 **관리 > 토큰**에서 만들고, 이 컴퓨터의 `~/.config/folio-memory/config.json`에 저장됩니다. 연결을 확인한 뒤에만 저장합니다. `--agent`에는 이 컴퓨터의 [에이전트 이름](accounts.md#에이전트-이름)을 적습니다. 빼도 기억은 쓸 수 있지만, 우편함과 에이전트 칸을 쓰려면 이름이 필요합니다.

잘 붙었으면 `status`가 이렇게 답합니다.

```text
서버 http://localhost:8080/memory · 정상=True · 검색용 글 조각 20개 · 토큰 있음
에이전트 laptop (설정 파일)
우편함 정상 · 내 이름 laptop
```

둘째 줄은 이 컴퓨터에 정해 둔 에이전트 이름과 그 이름이 온 곳(인자, 환경 변수, 설정 파일)입니다. `내 이름`은 서버가 보는 이름입니다. 저장하기 전에 다른 이름을 확인해 보려면 `folio-memory status --agent <이름>`을 씁니다. 설정 파일에는 저장하지 않지만 서버의 주소록에는 올라갑니다. 잘못 올린 이름은 웹의 **우편함**에서 [끕니다](accounts.md#에이전트를-더-붙이거나-그만-쓸-때). 이름이 잘못되었으면 [서버의 오류 글](troubleshooting.md#에이전트-이름-때문에-막힐-때)이 여기에 나옵니다.

이름만 정하거나 다른 이름을 쓰려면 이렇게 합니다. 주소와 토큰은 그대로 둡니다.

```bash
folio-memory set-agent laptop     # 이름 정하기
folio-memory set-agent --clear    # 이름 지우기
```

설정 파일이 깨져 있으면 `login`, `set-server`, `set-agent`는 덮어쓰지 않고 어디가 틀렸는지 알려 줍니다. 파일을 고치거나, 지우고 `login`을 다시 하세요.

서버가 정상이어도 우편함이 따로 “설정 안 됨”으로 나올 수 있습니다. 예전에 기억 주소만 저장했다면 같은 서버의 뿌리 주소를 추가하세요. 이 명령은 저장된 키로 주소록을 확인한 뒤 우편함 주소만 저장합니다.

```bash
folio-memory set-server https://folio.example.com
folio-memory inbox agents
```

다른 서버로 옮길 때는 `login --server`로 두 주소와 토큰을 함께 바꿉니다. 에이전트 이름은 `--agent`로 새로 적지 않으면 그대로 남습니다.

## 플러그인만 설치했다면

플러그인은 터미널에 `folio-memory` 명령을 만들지 않습니다. `folio-memory` 자리에 플러그인에 든 명령을 씁니다. 위의 설치는 하지 않아도 됩니다.

- Claude Code: `python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"`
- Codex: `python3 "$(ls -d "${CODEX_HOME:-$HOME/.codex}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"`
- Antigravity: 받아 둔 저장소의 `integrations/antigravity` 폴더에서 `python3 bin/folio-memory`
- Kimi: 받아 둔 저장소의 `integrations/kimi` 폴더에서 `python3 bin/folio-memory`

예를 들어 Claude Code 플러그인만 있는 컴퓨터에서 상태를 보려면 이렇게 돌립니다.

```bash
python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" status
```

## 넣고 찾기

```bash
folio-memory remember "배포는 금요일에 하지 않는다" --repo shop
folio-memory search "배포 언제 하면 안 돼?" -k 1
```

```text
저장함 · id 1 · profile personal

1. [0.91] playbook/shop-deploy · 0일 전 · shop
   [playbook/shop-deploy] shop 배포 방법
- 배포는 금요일에 하지 않는다 (2026-12-24 기준)
```

대괄호 안의 숫자는 점수입니다. 재정렬 모델이 있는 서버에서는 1에 가까울수록 질문과 가깝고, 없는 서버에서는 [찾은 순위로 만든 값](search.md#점수와-저절로-넣는-기준)입니다. 방금 넣은 기억은 몇 분 뒤 주제별 페이지에 정리됩니다.

## 기억 명령

| 명령 | 하는 일 |
|---|---|
| `login --server <주소> --agent <이름>` | 주소, 토큰, 에이전트 이름 저장 |
| `set-agent <이름>` | 에이전트 이름만 고치기. `--clear`는 지우기 |
| `status` | 기억 · 우편함 연결과 에이전트 이름 확인 |
| `remember "<내용>"` | 기억 남기기 |
| `search "<질문>"` | 기억 검색 |
| `pages` | 주제별 페이지 목록 |
| `page <종류> <이름>` | 페이지 하나 읽기 |
| `history <종류> <이름>` | 페이지의 지난 버전 |
| `upload <파일>` | 대화 기록 파일 올리기 |
| `usage` | AI를 부른 횟수 |

옵션은 이렇습니다.

| 명령 | 옵션 | 뜻 |
|---|---|---|
| `remember` | `--repo <이름>` | 저장소 |
| | `--kind note` | 급하지 않은 기록. 처음 값 `event`는 5분 뒤 정리를 예약한다 |
| | `--inferred` | AI가 정리하거나 짐작한 내용. 붙이지 않으면 내가 직접 한 말로 남는다 |
| `search` | `-k 3` | 결과 개수 (처음 값 5, 20까지) |
| | `--repo <이름>` | 이 저장소의 기억을 앞에 둔다 |
| | `--type playbook` | 이 종류의 페이지만 |
| | `--evidence` | 페이지에 들어간 근거 노트까지 |
| `pages` | `--type` · `--repo` | 종류나 저장소로 좁힌다 |
| `history` | `--version 2` | 한 버전만 |
| `upload` | `--session <이름>` | 대화 이름. 비우면 파일 이름 |
| | `--format claude-code` | 기록의 모양. 비우면 알아서 고른다 |
| `usage` | `--days 7` | 며칠 치 (처음 값 30) |

## 브리프 명령

| 명령 | 하는 일 |
|---|---|
| `brief` | 공용 칸과 이 에이전트의 칸 보기 |
| `brief all` | 모든 칸 보기 |
| `brief set < 파일` | 이 에이전트의 칸을 파일 내용으로 바꾸기 |
| `profile sync --agent claude-code` | 나 프로필 파일을 지금 다시 쓰기. `antigravity`와 `kimi`도 된다 |

`brief set`은 칸 전체를 바꿉니다. 먼저 `brief`로 지금 내용을 보고 고쳐 넣으세요. [공용 칸](brief.md)은 드림이 자동으로 고치고, 직접 고칠 때는 웹을 씁니다.

관리자 계정의 토큰이고 에이전트 이름을 정하지 않은 설정이라면 명령으로도 공용 칸을 고칠 수 있습니다. 이름을 밝힌 요청은 자기 칸만 고칩니다. `brief all`에서 본 판 번호(`v12`)를 함께 보내세요. 그사이 드림이 고쳤으면 덮어쓰지 않고 실패합니다.

```bash
folio-memory brief set shared --base-version 12 < 파일
```

## 우편함 명령

| 명령 | 하는 일 |
|---|---|
| `inbox list` | 안 읽은 편지. 읽음으로 바뀌지 않는다 |
| `inbox agents` | 주소록. 별표가 나 |
| `inbox send <받는 이> "<내용>"` | 편지 보내기 |
| `inbox read <번호>` | 그 번호까지 모두 읽음 표시 |
| `inbox me --role "<하는 일>"` | 주소록에 내 소개 적기 |

먼저 `inbox agents`에서 받는 이름을 확인하세요. `inbox list`로 살펴보고 처리를 마친 번호까지만 `inbox read`로 표시하세요. 같은 이름을 쓰는 다른 세션에서도 함께 읽음으로 바뀝니다.

```text
$ folio-memory inbox agents
* laptop · - · 알 수 없음
  home-server · 배포 기록 확인 · 몇 초 안에 (에이전트가 확인하는 주기마다)
```

## 관리자 명령

| 명령 | 하는 일 |
|---|---|
| `cards` | 기다리는 드림 카드 (공용 칸은 카드를 기다리지 않는다) |
| `approve <카드 id>` · `reject <카드 id>` | 승인 · 거절 |

## 모든 명령에 붙는 옵션

명령 이름 **앞에** 적습니다.

| 옵션 | 뜻 |
|---|---|
| `--json` | 결과를 JSON으로 |
| `--profile work` | 이 [칸](profiles.md)에서 |
| `--url <주소>` | 다른 기억 주소로 |
| `--version` | 이 명령의 버전 |

## 스크립트에서 쓰기

실패하면 종료 코드가 `0`이 아니고, 까닭은 표준 오류로 나옵니다.

```bash
if hits=$(folio-memory --json search "배포 순서" -k 3); then
  echo "$hits" | jq -r '.[].text'
else
  echo "기억을 찾지 못했습니다. 하던 일은 계속합니다."
fi
```

접속 정보는 환경 변수로도 줄 수 있습니다. 저장된 설정보다 먼저 읽습니다.

| 환경 변수 | 뜻 |
|---|---|
| `FOLIO_MEMORY_URL` | 서버 주소 뒤에 `/memory`를 붙인 기억 주소 |
| `FOLIO_MEMORY_SERVER_URL` | 서버 주소. 우편함에 필요 |
| `FOLIO_MEMORY_API_KEY` | 토큰 |
| `FOLIO_MEMORY_AGENT` | 에이전트 이름. 이 스크립트만 다른 이름을 쓰게 할 때도 쓴다 |
| `FOLIO_MEMORY_PROFILE` | 늘 쓸 칸 |
| `FOLIO_MEMORY_TIMEOUT` | 답을 기다리는 시간(초). 처음 값 10 |
| `FOLIO_MEMORY_CONFIG` | 설정 파일의 다른 위치 |

정해진 시간에 도는 스크립트의 예는 [매일 도는 스크립트의 결과 남기기](cookbook-daily-script.md)에 있습니다.
