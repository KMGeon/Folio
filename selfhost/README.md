# 내 서버에 Folio 띄우기

준비물은 Docker(compose v2)와 AI 회사 키 하나(OpenAI나 Gemini)입니다. 메모리 2GB, 디스크 5GB 이상을 권합니다. 리눅스와 macOS에서 돕니다. 윈도우는 WSL에서 쓰세요.

## 설치

```bash
git clone https://github.com/KMGeon/Folio.git
cd Folio/selfhost
./setup.sh                              # 이 컴퓨터에서만: http://localhost:8080
```

| 어디서 쓰나 | 명령 |
|---|---|
| 이 컴퓨터에서만 | `./setup.sh` |
| 집 안 다른 기기에서도 | `./setup.sh http://192.168.0.10:8080` (이 컴퓨터의 주소) |
| 인터넷에서 | `./setup.sh https://folio.example.com` (도메인이 이 서버를 가리키고 80·443이 열려 있어야 합니다. 인증서는 자동) |

집 안 `http://` 주소는 오가는 내용이 암호화되지 않습니다. 믿는 망에서만 쓰세요.

끝나면 주소와 **설치 코드**가 나옵니다.

1. 주소를 열어 설치 코드로 관리자 계정을 만듭니다.
2. **관리 > 설정**에서 AI 회사 키를 넣고, 정리용과 검색용 모델을 고릅니다.
3. **관리 > 시작하기**를 따라 에이전트를 붙입니다.

## 어떤 글이 어디로 가나

- 기억은 이 서버의 DB에만 저장됩니다.
- 정리와 검색을 위해 **대화와 기억의 글이 고른 AI 회사로 전송됩니다**. 비밀값처럼 보이는 글은 가린 뒤 보냅니다. 모든 모양을 잡지는 못합니다.
- 플러그인은 Claude Code로 여는 모든 폴더의 대화를 올립니다. 빼고 싶은 폴더는 `FOLIO_MEMORY_SKIP_DIRS=/경로1:/경로2` 환경 변수로 정합니다.

## 관리

모두 `selfhost/`에서 합니다.

| 하고 싶은 것 | 명령 |
|---|---|
| 업데이트 | 백업한 뒤 `git pull && ./setup.sh` |
| 상태 · 기록 | `docker compose ps` · `docker compose logs -f server memory worker` |
| 비밀번호를 잊었을 때 | `docker compose exec server folio-server reset-password <아이디>` |
| 멈추기 · 다시 켜기 | `docker compose stop` · `docker compose start` |
| 백업 | `docker compose exec -T db pg_dump -U postgres -Fc folio > folio.dump` 그리고 **`.env`도 함께** 보관 |
| 되살리기 | 아래 |

`docker compose down -v`는 **기억을 모두 지웁니다**.

### 백업에서 되살리기

```bash
# 백업해 둔 .env 를 selfhost/ 에 놓은 뒤
docker compose up -d --wait db
docker compose exec -T db pg_restore -U postgres -d folio --clean --if-exists < folio.dump
./setup.sh
```

### 주소 바꾸기

`.env`에서 `FOLIO_PUBLIC_URL`, `FOLIO_SITE_ADDRESS`, `FOLIO_HTTP_PORT`, `COMPOSE_FILE`을 고치고 `./setup.sh`를 다시 돌립니다. https면 `FOLIO_SITE_ADDRESS`는 도메인, `FOLIO_HTTP_PORT`는 `80`, `COMPOSE_FILE`은 `compose.yaml:compose.https.yaml`입니다.

### Google로 로그인하기

Google Cloud에서 OAuth 클라이언트(웹)를 만들고, 돌아올 주소에 `https://<내 주소>/api/auth/google/callback`을 넣습니다. `.env`의 `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `FOLIO_ALLOWED_EMAILS`를 모두 채우고 `./setup.sh`를 돌립니다. 이때부터는 Google로만 로그인합니다. 새 서버라면 처음 로그인한 허용 계정이 마스터가 됩니다.

**이미 아이디로 쓰던 서버라면** 바꾸기 전에 계정마다 Google 이메일을 이어 둡니다. 잇지 않으면 빈 새 계정으로 들어가게 됩니다.

```bash
docker compose exec server folio-server set-email <아이디> <Google 이메일>
```
