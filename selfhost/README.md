# 내 서버에 Folio 띄우기

준비물은 Docker(compose v2), `openssl`, AI 회사 키입니다. OpenAI나 Gemini는 키 하나, Claude는 Anthropic과 Voyage 키 두 개가 필요합니다. 메모리 2GB, 디스크 5GB 이상을 권합니다. 리눅스와 macOS에서 돕니다. 윈도우는 WSL에서 쓰세요.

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

끝나면 주소와 **설치 코드**가 나옵니다.

1. 주소를 열어 설치 코드로 첫 계정(마스터)을 만듭니다.
2. **관리 > 설정**에서 AI 회사를 고르고 키를 넣습니다. 정리와 검색에 쓸 모델은 알아서 정해집니다.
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
- 지금 버전은 **관리 > 설정** 맨 아래에 있습니다.

## 어떤 글이 어디로 가나

- 기억은 이 서버의 DB에만 저장됩니다.
- 정리와 검색을 위해 **대화와 기억의 글이 고른 AI 회사로 전송됩니다**. 비밀값처럼 보이는 글은 가린 뒤 보냅니다. 모든 모양을 잡지는 못합니다.
- 플러그인은 그 에이전트로 여는 모든 폴더의 대화를 올립니다. 빼고 싶은 폴더는 에이전트가 도는 컴퓨터의 셸 설정(예: `~/.zshrc`)에 `export FOLIO_MEMORY_SKIP_DIRS=/경로1:/경로2`를 적고, 새 터미널에서 에이전트를 엽니다. 서버의 `.env`에 적으면 듣지 않습니다.

## 관리

모두 `setup.sh`가 있는 폴더에서 합니다.

| 하고 싶은 것 | 명령 |
|---|---|
| 상태 · 기록 | `docker compose ps` · `docker compose logs -f server memory worker` |
| 비밀번호를 잊었을 때 | `docker compose exec server folio-server reset-password <아이디>` |
| 멈추기 · 다시 켜기 | `docker compose stop` · `docker compose start` |
| 백업 | `docker compose exec -T db pg_dump -U postgres -Fc folio > folio.dump` 그리고 **`.env`도 함께** 보관 |
| 되살리기 | 아래 |

`docker compose down -v`는 **기억을 모두 지웁니다**.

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

`.env`에서 `FOLIO_PUBLIC_URL`, `FOLIO_SITE_ADDRESS`, `FOLIO_HTTP_PORT`, `COMPOSE_FILE`을 고치고 `./setup.sh`를 다시 돌립니다. https면 `FOLIO_SITE_ADDRESS`는 도메인, `FOLIO_HTTP_PORT`는 `80`, `COMPOSE_FILE`은 `compose.yaml:compose.https.yaml`입니다. 소스에서 빌드하는 설정은 `setup.sh`가 알아서 붙입니다.

### Google로 로그인하기

Google Cloud에서 OAuth 클라이언트(웹)를 만들고, 돌아올 주소에 `https://<내 주소>/api/auth/google/callback`을 넣습니다. `.env`의 `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `FOLIO_ALLOWED_EMAILS`를 모두 채우고 `./setup.sh`를 돌립니다. 이때부터는 Google로만 로그인합니다. 새 서버라면 처음 로그인한 허용 계정이 마스터가 됩니다.

**이미 아이디로 쓰던 서버라면** 바꾸기 전에 계정마다 Google 이메일을 이어 둡니다. 잇지 않으면 빈 새 계정으로 들어가게 됩니다.

```bash
docker compose exec server folio-server set-email <아이디> <Google 이메일>
```
