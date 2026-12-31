# 에이전트에게 설치 맡기기

아래 글을 Claude Code나 Codex에 붙여 넣으면 서버를 띄우고 연결까지 합니다.

```text
Folio를 설치해 줘. 먼저 아래 명령으로 안내문을 받아 끝까지 읽고, 적힌 순서대로 해 줘.
curl -fsSL https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/agent-install.md
```

내가 할 일은 브라우저에서 한 번입니다: 계정 만들기, AI 회사 키 넣기, 토큰 복사하기. 키는 미리 받아 두면 빠릅니다.

| 회사 | 필요한 키 | 받는 곳 |
|---|---|---|
| OpenAI | 1개 | https://platform.openai.com/api-keys |
| Google Gemini | 1개 | https://aistudio.google.com/apikey |
| Claude | 2개 (Anthropic, Voyage) | https://platform.claude.com/settings/keys · https://dashboard.voyageai.com |

ChatGPT나 Claude 구독과 API 키는 다릅니다. 구독이 있어도 키는 따로 만들고 요금도 따로 냅니다.

**여기부터는 설치하는 에이전트가 읽는 글입니다.** 직접 설치하려면 [빠른 시작](quickstart.md)을 보세요.

## 설치하는 에이전트가 지킬 것

- 사용자가 쓰는 말로, 쉬운 말로 이야기합니다. 화면의 단추 이름은 한국어 그대로 적습니다. 로그인 화면만 브라우저 언어에 따라 영어로 나옵니다.
- **AI 키, 토큰, 비밀번호를 대화에 붙여 달라고 하지 않습니다.** AI 키와 비밀번호는 사용자가 브라우저에 넣고, 토큰은 클립보드에서 바로 넘깁니다. 화면에 출력하지도 않습니다. `.env`와 `~/.config/folio-memory/config.json`은 통째로 읽지 않습니다.
- 관리자 비밀번호가 필요한 설치(Docker, Python)와 이미 있는 것을 바꾸는 일은 먼저 묻습니다.
- `docker compose down -v`와 `folio_db` 볼륨 지우기는 **기억을 모두 지웁니다.** 설치가 꼬여도 쓰지 않습니다.
- 명령을 돌릴 때마다 셸이 새로 열릴 수 있습니다. 아래 상자는 하나씩 통째로 돌립니다. 샌드박스가 네트워크나 Docker를 막으면 허락을 받아 바깥에서 돌립니다.
- 이 글의 링크는 `https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/` 아래의 파일입니다. 필요하면 같은 방법으로 받아 읽습니다.
- 단계마다 적힌 **확인**이 통과해야 다음으로 갑니다. 안 되면 [막히면](#막히면)을 봅니다.

## 1단계. 한 번에 물어보기

아래 네 가지를 한 번에 묻습니다. 답이 없으면 처음 값으로 합니다.

| 물을 것 | 처음 값 |
|---|---|
| 이미 쓰는 Folio 서버가 있나요? 있으면 주소 | 없음. 이 컴퓨터에 새로 띄운다 |
| 어느 AI 회사의 키를 쓸 건가요? | OpenAI (키 하나로 된다) |
| 이 컴퓨터를 뭐라고 부를까요? 영어 소문자, 숫자, 하이픈만 | `laptop` |
| 대화를 올리지 않을 폴더가 있나요? | 없음 |

이 말도 꼭 전합니다: **"연결하면 이 프로그램으로 나눈 대화가 Folio 서버에 저장되고, 정리와 검색을 위해 고른 AI 회사로도 전송됩니다."** 싫다고 하면 멈춥니다.

- 서버가 이미 있으면 Docker 준비와 2단계, 3단계의 상자 둘을 건너뜁니다. 사용자에게는 그 서버의 웹에서 토큰만 만들어 복사하게 하고, 아래의 `http://localhost:8080`을 모두 그 주소로 바꿉니다.
- 이름을 정했으면 아래의 `laptop`을 모두 그 이름으로 바꿉니다.
- 올리지 않을 폴더가 있으면 4단계 **전에** 셸 설정(예: `~/.zshrc`)에 `export FOLIO_MEMORY_SKIP_DIRS=/경로1:/경로2`를 더합니다.

이어서 컴퓨터를 확인합니다. 읽기만 합니다.

```bash
uname -sm
docker compose version; docker info > /dev/null && echo "docker 켜짐" || echo "docker 를 쓸 수 없음"
openssl version
python3 -c 'import sys; v = sys.version_info; print("python", v.major, v.minor, "정상" if v >= (3, 10) else "낮음")'
curl -s -o /dev/null http://localhost:8080 && echo "8080 쓰는 중" || echo "8080 비어 있음"
ls -d ~/folio 2> /dev/null && echo "folio 폴더 있음"
docker volume inspect folio_db > /dev/null 2>&1 && echo "이전 설치의 DB 있음"
ls ~/.config/folio-memory/config.json 2> /dev/null && echo "이미 연결된 설정 있음"
df -h ~
```

| 나온 것 | 할 일 |
|---|---|
| docker 명령이 없거나 compose 버전이 안 나옴 | 설치해도 되는지 묻는다. macOS는 `brew install --cask docker-desktop` 뒤 `open -a Docker`(처음 켤 때 뜨는 약관 창은 사용자가 누른다. brew가 없으면 https://docs.docker.com/get-docker/ 에서 내려받는다), 리눅스는 https://docs.docker.com/engine/install/ 을 따른다 |
| docker가 꺼져 있음 | macOS는 `open -a Docker`, 리눅스는 `sudo systemctl start docker`로 켜고 `docker info`가 될 때까지 기다린다 |
| docker에 `permission denied` | 리눅스에서 사용자가 docker 그룹에 없다. 물어보고 `sudo usermod -aG docker $USER`를 한 뒤 다시 로그인하게 한다. `./setup.sh`를 `sudo`로 돌리지 않는다 (`.env`가 root 것이 되어 다음부터 막힌다) |
| python 낮음 | 플러그인은 `python3`라는 이름으로 부른다. 3.10 이상을 설치하고(애플 칩 맥은 `brew install python`, 인텔 맥이나 brew가 없는 맥은 https://www.python.org/downloads/ 의 설치 파일) `python3`가 새것을 가리키는지 다시 본다 |
| 8080 쓰는 중 | 2단계를 `./setup.sh http://localhost:8090`으로 하고, 아래의 8080을 모두 8090으로 바꾼다 |
| folio 폴더나 이전 설치의 DB가 있음 | 새로 깔지 않는다. 사용자에게 알리고, 업데이트를 원하면 [셀프호스트 안내](../../selfhost/README.md#업데이트)를 따른다 |
| 이미 연결된 설정 있음 | 이 컴퓨터는 다른 Folio에 연결되어 있다. 4단계의 `login`이 그 설정을 덮어쓰므로 바꿔도 되는지 묻는다 |
| 남은 디스크가 5GB보다 적음 | 알리고, 자리를 만든 뒤 이어서 한다 |
| 윈도우 (`MINGW`, `MSYS`, PowerShell) | 여기서는 플러그인이 돌지 않는다. 멈추고 사용자에게 알린다: 윈도우는 WSL 안에서 해 볼 수 있지만 아직 시험하지 않았다. PowerShell에서 `wsl --install`로 WSL을 깔고, Docker Desktop 설정의 **WSL integration**에서 그 배포판을 켜고, WSL 안에 에이전트를 설치해 맨 위의 글을 다시 붙여 넣는다. `uname`이 `Linux`면 이미 WSL 안이니 그대로 이어서 한다 |

## 2단계. 서버 띄우기

이미지 500MB쯤을 받습니다. 인터넷에 따라 몇 분 걸리니 시간 제한을 10분으로 넉넉히 둡니다.

```bash
cd ~ && curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd ~/folio && ./setup.sh
```

**확인**: 마지막에 `이 떴습니다`와 설치 코드가 나옵니다. 설치 코드가 출력에 보이는 것은 정상입니다. 첫 계정을 만들 때 한 번만 쓰이는 값이고, 다음 단계에서 클립보드로 넘기니 대화에 옮겨 적지는 않습니다.

## 3단계. 사용자가 브라우저에서 할 일

설치 코드를 클립보드에 담고 계정을 만드는 화면(`/login`)을 엽니다. `/`는 소개 화면이라 계정 칸이 없습니다. 아래는 macOS 명령입니다. 다른 환경은 [클립보드 명령](#클립보드-명령)으로 바꿉니다.

```bash
cd ~/folio && sed -n 's/^FOLIO_SETUP_CODE=//p' .env | tr -d '\n' | pbcopy && open http://localhost:8080/login
```

그리고 사용자에게 이렇게 말합니다. 고른 회사의 키 받는 곳(맨 위 표)도 함께 적습니다.

> 1. 열린 화면의 **설치 코드** 칸에 붙여 넣고, 아이디(영문자와 숫자 2~32자)와 비밀번호(12자 이상)를 정해 **관리자 만들기**를 누르세요. 영어 화면이면 **Create admin**입니다. 코드는 이미 복사해 두었습니다.
> 2. **관리 > 설정**에서 **회사 고르기**를 눌러 회사를 고르고, 키를 붙여 넣은 뒤 **확인하고 저장**을 누르세요.
> 3. **관리 > 토큰**에서 **새 토큰**을 눌러 이름만 적고 만든 다음, **토큰 복사**를 누르세요.
> 4. 토큰은 여기에 붙여 넣지 말고 "복사했어"라고만 말해 주세요.

**확인**: "복사했어"라는 답을 받으면 AI 키가 들어갔는지 봅니다. 이 명령은 클립보드를 건드리지 않습니다.

```bash
cd ~/folio && docker compose exec -T memory python -c "import json, urllib.request as u; d = json.load(u.urlopen('http://127.0.0.1:8000/health')); print('정리용 AI', d['llm'], '검색용 AI', d['embed'])"
```

둘 다 `True`여야 합니다. `False`면 2번을 다시 하게 합니다. 저장하고 바로는 10초쯤 `False`일 수 있습니다.

## 4단계. 붙이기

지금 이 글을 읽는 프로그램에 맞는 것을 돌립니다. 둘 다 쓰는 사용자라면 둘 다 합니다.

**Claude Code**

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
```

**Codex**

```bash
codex plugin marketplace add KMGeon/Folio
codex plugin add folio-memory@folio-memory
```

**Antigravity, Hermes, MCP를 쓰는 다른 에이전트**는 [에이전트 붙이기](integrations.md)를 따릅니다.

이어서 클립보드의 토큰으로 로그인합니다. 토큰은 화면에 나오지 않고, 성공하면 클립보드를 비웁니다. 한 컴퓨터의 프로그램들은 이 설정을 함께 쓰므로 한 번만 합니다.

```bash
folio="$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory "${CODEX_HOME:-$HOME/.codex}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory 2> /dev/null | sort -V | tail -1)"
pbpaste | python3 "$folio" login --server http://localhost:8080 --agent laptop && pbcopy < /dev/null
```

**확인**: `저장함`이 나옵니다. `연결 실패`가 나오면 클립보드에 다른 것이 들어 있기 쉽습니다. 토큰을 다시 복사하게 하고 다시 돌립니다.

## 5단계. 기억이 되는지 보기

설치한 사실을 첫 기억으로 남기고 찾아봅니다. 남긴 기억은 지워지지 않으니 시험용 글은 넣지 않습니다.

```bash
folio="$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory "${CODEX_HOME:-$HOME/.codex}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory 2> /dev/null | sort -V | tail -1)"
python3 "$folio" status
python3 "$folio" remember --inferred "Folio를 $(date +%F)에 설치했다. 이 컴퓨터의 에이전트 이름은 laptop이고 주소는 http://localhost:8080이다."
sleep 10; python3 "$folio" search "Folio 설치한 날"
```

**확인**: `정상=True`, `우편함 정상`이 나오고, 마지막 줄에서 방금 남긴 기억이 나옵니다. 안 나오면 10초 뒤에 `search`만 한 번 더 합니다.

## 6단계. 마무리

먼저 단계마다 **확인**이 통과했는지를 있는 그대로 알립니다. 건너뛰거나 안 된 것이 있으면 그것도 적습니다. 이어서 아래 다섯 가지를 전합니다.

1. **지금 할 일**: 이 프로그램을 껐다 켜서 새 대화를 엽니다. 지금 대화에는 아직 붙지 않습니다. Codex는 새로 열 때 훅을 허락하라는 화면이 나옵니다. 나오지 않으면 `/hooks`를 입력합니다.
2. **써 보기**: "앞으로 커밋 메시지는 한국어로 써. 기억해"라고 하고, 새 대화에서 "커밋 메시지는 어떻게 쓰기로 했지?"라고 묻습니다.
3. **주소와 폴더**: 웹 화면은 http://localhost:8080, 설치 폴더는 `~/folio`입니다.
4. **꼭 보관할 것**: `~/folio/.env`를 잃으면 기억을 열 수 없습니다. 안전한 곳에 복사해 둡니다.
5. **컴퓨터를 다시 켰을 때**: Docker가 켜지면 Folio도 저절로 켜집니다. macOS는 Docker Desktop 설정에서 로그인할 때 켜지게 해 둡니다.

## 클립보드 명령

| 환경 | 담기 (`pbcopy` 자리) | 꺼내기 (`pbpaste` 자리) | 브라우저 열기 (`open` 자리) |
|---|---|---|---|
| macOS | `pbcopy` | `pbpaste` | `open` |
| 리눅스 (Wayland) | `wl-copy` | `wl-paste -n` | `xdg-open` |
| 리눅스 (X11) | `xclip -selection clipboard` | `xclip -selection clipboard -o` | `xdg-open` |
| 윈도우 WSL | `clip.exe` | `powershell.exe -NoProfile -Command Get-Clipboard` | `explorer.exe` |

화면이 없는 서버라 클립보드를 쓸 수 없으면, 사용자에게 자기 터미널에서 4단계의 `login`을 `pbpaste |`와 `&&` 뒤를 빼고 직접 돌리게 합니다. 토큰을 물을 때 붙여 넣으면 되고, 글자는 보이지 않습니다.

## 막히면

| 보이는 것 | 할 일 |
|---|---|
| `이미지를 받지 못했습니다` | 인터넷과 `docker info`를 보고 `./setup.sh`를 다시 돌린다. 여러 번 돌려도 된다 |
| `뜨지 않은 서비스가 있습니다` | `cd ~/folio && docker compose logs --tail 50`에서 오류를 찾는다 |
| `이전 설치의 DB … .env가 없습니다` | 전에 쓰던 `.env`를 `~/folio`에 돌려놓게 한다. 볼륨을 지우지 않는다 |
| `설치 코드가 맞지 않습니다` | 클립보드에 다른 것이 들어 있다. 3단계의 첫 상자를 다시 돌려 코드를 다시 담는다 |
| `다른 사이트에서 온 요청은 받지 않습니다` | 브라우저 주소가 `./setup.sh`가 알려 준 주소와 같은지 본다 |
| 키를 저장할 때 오류 | 저장하기 전에 그 회사의 모델을 실제로 불러 본다. 키를 빠짐없이 복사했는지, 그 회사에 결제 수단을 넣어 쓸 수 있는 잔액이 있는지 보게 한다 |
| `연결 실패`와 401 | 토큰이 아니거나 잘렸다. 새 토큰을 만들어 복사하게 한다 |
| `can't find '__main__' module` | 플러그인이 설치되지 않아 명령을 찾지 못했다. 플러그인 설치 명령을 다시 돌려 출력을 본다 |
| `unknown url type` | 주소에 `http://`나 `https://`가 빠졌다. 끝에 `/memory`도 붙이지 않는다 |

그래도 안 되면 [문제 해결](troubleshooting.md)을 보고, 어디까지 되었고 무엇이 막혔는지 오류 문구와 함께 사용자에게 알립니다.
