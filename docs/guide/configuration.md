# 서버 설정값

서버 설정은 설치 폴더의 `.env` 하나에 있습니다. 처음 설치할 때 `setup.sh`가 만듭니다. 고친 뒤에는 `./setup.sh`를 다시 돌립니다.

> [!IMPORTANT]
> `.env`에는 비밀값이 들어 있습니다. 남에게 보이거나 git에 올리지 마세요. 잃어버리면 데이터베이스와 저장한 AI 키를 열 수 없으니 백업할 때 꼭 함께 보관합니다.

## 바꿔도 되는 값

| 이름 | 처음 값 | 뜻 |
|---|---|---|
| `FOLIO_TIMEZONE` | 서버 컴퓨터의 시간대. 알아내지 못하면 `UTC` | 화면의 시각, 하루의 경계, 하루 정리가 도는 시각과 예약 작업의 일정 글 (예: `Asia/Seoul`) |
| `FOLIO_LANGUAGE` | `한국어` | 기억을 쓰는 말 (예: `English`). 화면은 한국어뿐이다 |
| `FOLIO_OWNER_NAME` | `사용자님` | 에이전트가 나를 부르는 이름. `님`으로 끝나게 적는다 |
| `FOLIO_HUMAN_DESK` | 없음 | 사람의 허락이 필요한 편지를 대신 받을 에이전트의 이름 (예: `home-server`) |
| `MEMORY_WORK_REPO_PATTERNS` | `[]` | `work` [칸](profiles.md)에 넣을 저장소 이름 규칙 |
| `MEMORY_MIN_SIMILARITY` | 없음 | 재정렬 모델이 없는 서버에서, 뜻이 이만큼 가까운 기억은 낱말이 안 맞아도 [저절로 넣는다](search.md#점수와-저절로-넣는-기준). 0에서 1 사이의 숫자이고, 알맞은 값은 검색용 모델마다 다르다 |
| `MEMORY_EXTRACT_EVERY_TURNS` | `5` | 대화 중에 이만큼 주고받을 때마다 노트를 뽑는다. 키우면 AI를 덜 부르고, `0`이면 대화가 멈추거나 끝난 뒤에만 뽑는다 |
| `MEMORY_EXTRACT_QUIET_SECONDS` | `300` | 대화가 이만큼(초) 멈추면 나머지 노트를 뽑는다 |
| `MEMORY_DREAM_NOTES_DELAY_SECONDS` | `1800` | 대화에서 나온 노트를 이만큼(초) 모았다가 페이지로 정리한다 |
| `MEMORY_REVIEW_DAILY_RUNS` | `20` | 겹치거나 어긋난 페이지를 정리하는 [돌아보기](dream.md#돌아보기)가 하루에 칸마다 AI를 부르는 횟수. `0`이면 돌아보지 않는다 |
| `MEMORY_DREAM_AUTO_APPLY` | `true` | 드림이 낸 [카드](dream.md)(페이지 합치기, 나누기, 이름 바꾸기)를 바로 반영한다. `false`면 웹에서 승인할 때까지 기다리고, 나 프로필과 돌아보기도 멈춘다 |

`FOLIO_HUMAN_DESK`와 `MEMORY_`로 시작하는 위의 값은 `.env`에 줄이 없습니다. 쓰려면 새로 적습니다.

에이전트의 이름은 여기에 적지 않습니다. 에이전트가 있는 컴퓨터에서 [프로그램마다 정합니다](integrations.md#프로그램마다-이름-정하기).

## 주소와 로그인

| 이름 | 뜻 |
|---|---|
| `FOLIO_PUBLIC_URL` | 브라우저로 여는 주소. 다르면 로그인이 막힌다 |
| `FOLIO_SITE_ADDRESS` · `FOLIO_HTTP_PORT` · `COMPOSE_FILE` | 주소에 맞춰 함께 바꾼다 |
| `GOOGLE_CLIENT_ID` · `GOOGLE_CLIENT_SECRET` · `FOLIO_ALLOWED_EMAILS` | Google 로그인. 셋을 모두 채운다 |

바꾸는 순서는 셀프호스트 안내의 [주소 바꾸기](../../selfhost/README.md#주소-바꾸기)와 [Google로 로그인하기](../../selfhost/README.md#google로-로그인하기)에 있습니다.

## AI 키를 환경 변수로 주기

보통은 설정 화면에서 넣습니다. 파일로 관리하고 싶다면 `.env`에 적어도 됩니다. 화면에 저장한 키가 있으면 그것을 먼저 씁니다.

| 이름 | 회사 |
|---|---|
| `OPENAI_API_KEY` | OpenAI |
| `ANTHROPIC_API_KEY` | Anthropic |
| `GEMINI_API_KEY` | Google Gemini |
| `VOYAGE_API_KEY` | Voyage AI |

OpenAI나 Gemini 키를 여기에 적었다면 **관리 > 설정**에서 그 회사를 고르고 저장까지 해야 켜집니다. 키를 다시 넣지는 않습니다.

## 손대지 않는 값

| 이름 | 바꾸면 |
|---|---|
| `POSTGRES_PASSWORD` · `SERVER_DB_PASSWORD` · `MEMORY_DB_PASSWORD` | 이미 만든 데이터베이스를 열 수 없다 |
| `MEMORY_SECRET_KEY` | 저장한 AI 키를 모두 다시 넣어야 한다 |
| `FOLIO_SETUP_CODE` | 첫 계정을 만들 때 한 번 쓰는 설치 코드. 계정이 생긴 뒤에는 쓰이지 않는다 |
| `MEMORY_SERVICE_KEY` | 서버와 기억 엔진이 서로를 확인하는 값 |
| `FOLIO_VERSION` | `setup.sh`가 적는다 |
