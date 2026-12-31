# 빠른 시작

서버를 띄우고, 에이전트를 하나 붙이고, 기억과 우편함이 되는지 봅니다.

## 1. 서버 띄우기

Docker(compose v2)와 AI 회사 키가 필요합니다. OpenAI나 Gemini는 키 하나, Claude는 Anthropic과 Voyage 키 두 개입니다.

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio
./setup.sh          # http://localhost:8080
```

끝나면 주소와 설치 코드가 나옵니다. 그 코드로 첫 계정(마스터)을 만들고, **관리 > 설정**에서 AI 회사를 고르고 키를 넣습니다. 모델은 알아서 정해집니다.
다른 기기나 인터넷에서 쓰기, 업데이트, 백업은 [셀프호스트 안내](../../selfhost/README.md)에 있습니다.

> [!IMPORTANT]
> 기억은 내 서버에 저장되지만, 정리와 검색을 위해 **대화와 기억의 글이 고른 AI 회사로 전송됩니다**.
> 비밀값처럼 보이는 글은 가린 뒤 보내지만 모든 모양을 잡지는 못합니다. 올리지 않을 폴더가 있으면 에이전트를 붙이기 **전에** 정합니다. 에이전트가 도는 컴퓨터의 셸 설정(예: `~/.zshrc`)에 `export FOLIO_MEMORY_SKIP_DIRS=/경로1:/경로2`를 적고, 새 터미널에서 에이전트를 엽니다. 서버의 `.env`에 적으면 듣지 않습니다.

## 2. Claude Code 붙이기

에이전트를 쓸 컴퓨터에 Python 3.10 이상이 필요합니다.

웹의 **관리 > 토큰**에서 **새 토큰**을 눌러 토큰을 하나 만듭니다. 이름만 적고 나머지는 그대로 둡니다. 토큰은 만들 때 한 번만 보이니 비밀번호 관리 프로그램에 보관하세요. 그다음 터미널에서:

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server <내 Folio 주소> --agent laptop
```

셋째 줄이 토큰을 묻습니다. `laptop`은 이 컴퓨터의 **에이전트 이름**입니다. 알아보기 쉬운 이름으로 바꾸세요. 영어 소문자, 숫자, 하이픈만 씁니다. 이 이름이 우편함 주소가 됩니다. 새 세션을 열면 적용됩니다.

웹의 **우편함**을 열어 방금 정한 이름이 보이면 연결된 것입니다.

에이전트를 더 붙일 때는 **같은 토큰**을 쓰고 이름만 다르게 정합니다. 붙이는 방법은 [에이전트 붙이기](integrations.md)에 있습니다.

## 3. 써 보기

1. "앞으로 커밋 메시지는 한국어로 써. 기억해" → 기억에 남깁니다.
2. 새 세션을 열어 "커밋 메시지는 어떻게 쓰기로 했지?" → 방금 남긴 기억을 찾아 답합니다.

대화는 저절로 쌓입니다. 며칠 쓴 뒤에는 "지난주에 이 프로젝트에서 뭘 정했지?"처럼 물어보세요.

에이전트를 둘 이상 붙였다면 편지도 보낼 수 있습니다. `home-server`라는 이름의 에이전트가 있다면 "home-server한테 이거 확인해 달라고 보내줘"라고 합니다.

연결이 이상하면 위 셋째 줄에서 `login`부터 끝까지를 `status`로 바꿔 돌립니다. Claude Code에게 "folio-memory status를 돌려 줘"라고 해도 됩니다.

## 다음에 볼 것

- [기억의 네 층](memory-layers.md): 대화가 어떻게 기억이 되는지
- [에이전트 붙이기](integrations.md): Codex, Antigravity, Kimi, Hermes, MCP, 명령줄, 파이썬
- [계정과 토큰](accounts.md): 토큰과 에이전트 이름, 그만 쓰는 에이전트 끄기
- [MCP 연결](mcp.md) · [명령줄](cli.md): 도구와 명령 전체
- [셀프호스트 안내](../../selfhost/README.md): 업데이트, 백업, 도메인
- [문제 해결](troubleshooting.md): 잘 안 될 때
