# 빠른 시작

서버를 띄우고, 에이전트를 하나 붙이고, 기억이 되는지 봅니다. 직접 하는 순서입니다. Claude Code나 Codex가 대신 하게 하려면 [에이전트에게 설치 맡기기](agent-install.md)의 글을 붙여 넣으세요.

## 준비물

| 준비물 | 자세히 |
|---|---|
| 컴퓨터 | macOS(애플 칩, 인텔)나 리눅스. 윈도우의 WSL 2는 아직 시험하지 않았습니다. 메모리 2GB, 디스크 5GB쯤 |
| Docker | [Docker Desktop](https://docs.docker.com/get-docker/)이나 Docker Engine과 compose v2. `docker compose version`으로 확인한다 |
| Python 3.10 이상 | 에이전트를 쓰는 컴퓨터에 필요하다. `python3 --version`으로 확인한다. macOS에 원래 있는 것은 3.9라서 새로 깐다. 애플 칩 맥은 `brew install python`, 인텔 맥은 https://www.python.org/downloads/ 의 설치 파일이 빠르다 |
| AI 회사의 API 키 | 아래 표 |

| 회사 | 필요한 키 | 받는 곳 |
|---|---|---|
| OpenAI | 1개 | https://platform.openai.com/api-keys |
| Google Gemini | 1개 | https://aistudio.google.com/apikey |
| Claude | 2개 (Anthropic, Voyage) | https://platform.claude.com/settings/keys · https://dashboard.voyageai.com |

ChatGPT나 Claude 구독은 API 키가 아닙니다. 구독이 있어도 키는 따로 만들고 요금도 따로 냅니다. 키를 저장할 때 모델을 실제로 불러 보므로, 결제 수단을 넣고 쓸 수 있는 잔액이 있어야 합니다. 회사마다 쓰는 모델은 [AI 모델 고르기](ai-models.md)에 있습니다.

윈도우의 WSL에서 해 보려면 Docker Desktop 설정의 **WSL integration**을 켜고, 아래 명령과 에이전트를 모두 WSL 안에서 돌립니다.

## 1. 서버 띄우기

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio
./setup.sh
```

처음에는 이미지를 받느라 몇 분 걸립니다. 끝나면 이렇게 나옵니다.

```text
Folio 0.21.0 이 떴습니다: http://localhost:8080
설치 코드: 3f9c…
```

설치 코드는 첫 계정을 만들 때 한 번 씁니다. 놓쳤으면 `./setup.sh`를 다시 돌리면 또 나옵니다. 기억과 설정은 그대로입니다.

8080을 이미 쓰고 있다면 처음부터 `./setup.sh http://localhost:8090`으로 돌립니다. 다른 기기나 인터넷에서 쓰기, 업데이트, 백업은 [셀프호스트 안내](../../selfhost/README.md)에 있습니다.

> [!IMPORTANT]
> 기억은 내 서버에 저장되지만, 정리와 검색을 위해 **대화와 기억의 글이 고른 AI 회사로 전송됩니다**.
> 비밀값처럼 보이는 글은 가린 뒤 보내지만 모든 모양을 잡지는 못합니다. 올리지 않을 폴더가 있으면 에이전트를 붙이기 **전에** 정합니다. 에이전트가 도는 컴퓨터의 셸 설정(예: `~/.zshrc`)에 `export FOLIO_MEMORY_SKIP_DIRS=/경로1:/경로2`를 적고, 새 터미널에서 에이전트를 엽니다. 서버의 `.env`에 적으면 듣지 않습니다.

## 2. 브라우저에서 세 가지 하기

1. **계정 만들기**: http://localhost:8080/login 을 엽니다. 설치 코드, 아이디(영문자와 숫자 2~32자), 비밀번호(12자 이상)를 넣고 **관리자 만들기**를 누릅니다. 영어 화면이면 **Create admin**입니다. `/login` 없이 열면 소개 화면이 나옵니다.
2. **AI 고르기**: **관리 > 설정**에서 **회사 고르기**를 누릅니다. 회사를 고르고 키를 붙여 넣은 뒤 **확인하고 저장**을 누릅니다. 모델은 알아서 정해집니다.
3. **토큰 만들기**: **관리 > 토큰**에서 **새 토큰**을 누릅니다. 이름만 적고 나머지는 그대로 둡니다. 토큰은 만들 때 한 번만 보이니 비밀번호 관리 프로그램에 보관하세요.

## 3. Claude Code 붙이기

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server http://localhost:8080 --agent laptop
```

- 셋째 줄이 토큰을 물으면 붙여 넣습니다. 글자는 보이지 않습니다. `저장함`이 나오면 됩니다.
- 주소는 `http://`나 `https://`부터 적고, 끝에 `/memory`를 붙이지 않습니다.
- `laptop`은 이 컴퓨터의 **에이전트 이름**입니다. 알아보기 쉬운 이름으로 바꾸세요. 영어 소문자, 숫자, 하이픈만 씁니다. 이 이름이 우편함 주소가 됩니다.

웹의 **우편함**을 열어 방금 정한 이름이 보이면 연결된 것입니다. Claude Code는 새 세션부터 기억을 씁니다.

에이전트를 더 붙일 때는 **같은 토큰**을 쓰고 이름만 다르게 정합니다. 붙이는 방법은 [에이전트 붙이기](integrations.md)에 있습니다.

## 4. 써 보기

1. "앞으로 커밋 메시지는 한국어로 써. 기억해" → 기억에 남깁니다.
2. 새 세션을 열어 "커밋 메시지는 어떻게 쓰기로 했지?" → 방금 남긴 기억을 찾아 답합니다.

대화는 저절로 쌓입니다. 며칠 쓴 뒤에는 "지난주에 이 프로젝트에서 뭘 정했지?"처럼 물어보세요.

에이전트를 둘 이상 붙였다면 편지도 보낼 수 있습니다. `home-server`라는 이름의 에이전트가 있다면 "home-server한테 이거 확인해 달라고 보내줘"라고 합니다.

연결이 이상하면 3번의 셋째 줄에서 `login`부터 끝까지를 `status`로 바꿔 돌립니다. Claude Code에게 "folio-memory status를 돌려 줘"라고 해도 됩니다.

## 다음에 볼 것

- [기억의 네 층](memory-layers.md): 대화가 어떻게 기억이 되는지
- [에이전트 붙이기](integrations.md): Codex, Antigravity, Kimi, Hermes, MCP, 명령줄, 파이썬
- [계정과 토큰](accounts.md): 토큰과 에이전트 이름, 그만 쓰는 에이전트 끄기
- [MCP 연결](mcp.md) · [명령줄](cli.md): 도구와 명령 전체
- [셀프호스트 안내](../../selfhost/README.md): 업데이트, 백업, 도메인
- [문제 해결](troubleshooting.md): 잘 안 될 때
