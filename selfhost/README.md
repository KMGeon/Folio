# 내 서버에 Folio 띄우기

설치하고, 업데이트하고, 백업하는 법입니다. 처음이라면 에이전트를 붙이는 데까지 이어지는 [빠른 시작](../docs/guide/quickstart.md)을 따라가세요. Claude Code나 Codex에게 [설치를 맡길](../docs/guide/agent-install.md) 수도 있습니다.

| 준비물 | 자세히 |
|---|---|
| 컴퓨터 | macOS(애플 칩, 인텔)나 리눅스. 윈도우의 WSL 2는 아직 시험하지 않았습니다. 메모리 2GB, 디스크 5GB 이상 |
| Docker | [Docker Desktop](https://docs.docker.com/get-docker/)이나 Docker Engine과 compose v2 (`docker compose version`) |
| `bash`, `curl`, `openssl` | macOS와 대부분의 리눅스에 있다. 알파인처럼 작은 리눅스는 따로 깐다 |
| AI 회사의 API 키 | OpenAI나 Gemini는 하나, Claude는 Anthropic과 Voyage 두 개. [받는 곳](../docs/guide/quickstart.md#준비물) |

## 설치

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio
./setup.sh                              # 이 컴퓨터에서만: http://localhost:8080
```

| 어디서 쓰나 | 명령 |
|---|---|
| 이 컴퓨터에서만 | `./setup.sh` |
| 집 안 다른 기기에서도 | `./setup.sh http://192.168.0.10:8080` (이 컴퓨터의 주소) |
| 인터넷에서 | `./setup.sh https://folio.example.com` (도메인이 이 서버를 가리키고 80·443이 열려 있어야 합니다. 인증서는 자동) |

8080을 이미 쓰고 있다면 `./setup.sh http://localhost:8090`처럼 다른 포트를 줍니다. 한 번 돌린 뒤라면 [주소 바꾸기](#주소-바꾸기)를 따릅니다.

집 안 `http://` 주소는 오가는 내용이 암호화되지 않습니다. 믿는 망에서만 쓰세요.

`http://` 주소로 설치했으면 서버가 있는 컴퓨터에서도 **그 주소 그대로** 엽니다. `http://192.168.0.10:8080`으로 설치하고 `localhost`로 열면 로그인이 거절됩니다.

끝나면 주소와 **설치 코드**가 나옵니다. 다시 보려면 `./setup.sh`를 또 돌립니다. 여러 번 돌려도 기억과 설정은 그대로입니다.

1. 주소 뒤에 `/login`을 붙여 엽니다 (예: http://localhost:8080/login). 설치 코드, 아이디(영문자와 숫자 2~32자), 비밀번호(12자 이상)를 넣고 **관리자 만들기**를 누릅니다. 영어 화면이면 **Create admin**입니다. 이 첫 계정이 마스터입니다.
2. **관리 > 설정**에서 **회사 고르기**를 눌러 AI 회사를 고르고 키를 넣습니다. 정리와 검색에 쓸 모델은 알아서 정해집니다.
3. **관리 > 시작하기**를 따라 토큰을 하나 만들고 에이전트를 붙입니다. 에이전트가 여럿이어도 같은 토큰을 쓰고, 프로그램마다 [이름만 다르게](../docs/guide/accounts.md#토큰과-에이전트) 정합니다.

설정과 비밀값은 모두 이 폴더의 `.env` 하나에 있습니다. `setup.sh`가 무작위로 만듭니다.

## 업데이트

`folio` 폴더의 **바로 위 폴더**에서 같은 묶음을 다시 풀고 `setup.sh`를 돌립니다. `.env`와 기억은 그대로 이어집니다.

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio && ./setup.sh
```

- 바꾸기 전에 DB를 `backups/`에 저장합니다. 저장하지 못하면 업데이트를 멈춥니다. 오래된 백업은 직접 지웁니다.
- 무엇이 바뀌었는지는 https://github.com/KMGeon/Folio/releases 에서 봅니다.
- 정해진 버전을 쓰려면 주소의 `latest/download`를 `download/v<버전>`으로 바꿉니다 (예: `download/v0.15.0`).
- 지금 버전은 **관리 > 설정**의 오른쪽 위에 있습니다.
- 하던 일을 마치고 바꾸므로 몇 분 걸릴 수 있습니다.

## 어떤 글이 어디로 가나

- 기억은 이 서버의 DB에만 저장됩니다.
- 정리와 검색을 위해 **대화와 기억의 글이 고른 AI 회사로 전송됩니다**. 비밀값처럼 보이는 글은 가린 뒤 보냅니다. 모든 모양을 잡지는 못합니다.
- 플러그인은 그 에이전트로 여는 모든 폴더의 대화를 올립니다. 빼고 싶은 폴더는 에이전트가 도는 컴퓨터의 셸 설정(예: `~/.zshrc`)에 `export FOLIO_MEMORY_SKIP_DIRS=/경로1:/경로2`를 적고, 새 터미널에서 에이전트를 엽니다. 서버의 `.env`에 적으면 듣지 않습니다.

## 관리

모두 `setup.sh`가 있는 폴더에서 합니다.

| 하고 싶은 것 | 명령 |
|---|---|
| 상태 · 기록 | `docker compose ps` · `docker compose logs -f server memory worker` (인증서 문제는 `proxy`) |
| 비밀번호를 잊었을 때 | `docker compose exec server folio-server reset-password <아이디>` |
| 멈추기 · 다시 켜기 | `docker compose stop` · `docker compose start`. 컴퓨터를 다시 켜면 Docker와 함께 저절로 켜진다. 직접 멈춘 것은 다시 켤 때까지 멈춰 있다 |
| 백업 | `docker compose exec -T db pg_dump -U postgres -Fc folio > folio.dump` 그리고 **`.env`도 함께** 보관 |
| 되살리기 | 아래 |

`docker compose down -v`는 **기억을 모두 지웁니다**. Folio를 완전히 지울 때만 쓰고, 그다음 설치 폴더를 지웁니다.

### 백업에서 되살리기

지금 DB를 백업의 내용으로 **통째로 바꿉니다**. 새 컴퓨터라면 백업해 둔 `.env`를 먼저 이 폴더에 놓습니다.

```bash
docker compose stop
docker compose up -d --wait db
docker compose exec -T db pg_restore -U postgres -d postgres --clean --if-exists --create < folio.dump
./setup.sh
```

### 옛 버전으로 돌아가기

DB는 새 버전에 맞게 바뀌어 있어서 이미지만 옛것으로 되돌릴 수 없습니다. 업데이트 때 만든 백업을 함께 씁니다. 그 뒤에 쌓인 기억은 사라집니다.

1. 돌아갈 버전의 묶음을 다시 풉니다 (주소의 `latest/download`를 `download/v<버전>`으로).
2. `.env`의 `FOLIO_VERSION`을 그 버전으로 고칩니다.
3. 위의 **백업에서 되살리기**를 `backups/folio-<버전>-<날짜>.dump`로 합니다.

### 소스에서 직접 빌드하기

저장소를 받아 `selfhost/setup.sh`를 돌리면 이미지를 받지 않고 그 소스로 빌드합니다. 업데이트는 직접 백업한 뒤 `git pull && ./setup.sh`입니다.

### 주소 바꾸기

`.env`에서 네 줄을 함께 고치고 `./setup.sh`를 다시 돌립니다. 주소를 붙이지 않고 `./setup.sh`만 돌립니다.

| | 이 컴퓨터에서만 (다른 포트) | 집 안 다른 기기에서도 | 인터넷에서 |
|---|---|---|---|
| `FOLIO_PUBLIC_URL` | `http://localhost:8090` | `http://192.168.0.10:8080` | `https://folio.example.com` |
| `FOLIO_SITE_ADDRESS` | `:80` | `:80` | `folio.example.com` |
| `FOLIO_HTTP_PORT` | `127.0.0.1:8090` | `8080` | `80` |
| `COMPOSE_FILE` | `compose.yaml` | `compose.yaml` | `compose.yaml:compose.https.yaml` |

- `FOLIO_HTTP_PORT`에서 `127.0.0.1:`을 빼면 같은 망의 다른 기기도 들어올 수 있습니다.
- 에이전트를 이미 붙였다면 컴퓨터마다 `login`을 새 주소로 다시 합니다.
- 소스에서 빌드하는 설정은 `setup.sh`가 알아서 붙입니다.

### Google로 로그인하기

Google Cloud에서 OAuth 클라이언트(웹)를 만들고, 돌아올 주소에 `FOLIO_PUBLIC_URL`의 값 뒤에 `/api/auth/google/callback`을 붙여 넣습니다 (예: `https://folio.example.com/api/auth/google/callback`). `.env`의 `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `FOLIO_ALLOWED_EMAILS`를 모두 채우고 `./setup.sh`를 돌립니다. 이때부터는 Google로만 로그인합니다. 새 서버라면 처음 로그인한 허용 계정이 마스터가 됩니다.

**이미 아이디로 쓰던 서버라면** 바꾸기 전에 계정마다 Google 이메일을 이어 둡니다. 잇지 않으면 빈 새 계정으로 들어가게 됩니다.

```bash
docker compose exec server folio-server set-email <아이디> <Google 이메일>
```
