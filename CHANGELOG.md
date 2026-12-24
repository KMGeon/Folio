# 변경 기록

Folio 서버 묶음(server·memory·web·db 이미지와 설치 묶음)의 버전별 변경입니다. 에이전트 플러그인은 [`plugins/CHANGELOG.md`](plugins/CHANGELOG.md)에 따로 적습니다.

버전은 [유의적 버전](https://semver.org/lang/ko/)을 따릅니다. 1.0 전에는 가운데 숫자가 오를 때 손으로 할 일이 생길 수 있고, 그때는 **업데이트할 때 할 일**에 적습니다.

## [다음 버전]

### 추가

- 로그인하지 않아도 볼 수 있는 화면: 문서(`/docs`), API 문서(`/docs/api`), 쓰임새(`/use-cases`), 상태(`/status`). 첫 화면 위의 메뉴에서 엽니다.
- 문서에 MCP 연결, 명령줄, 보안과 개인정보를 더했습니다.

### 없앰

- **자료** 메뉴의 스킬·지침·메모 화면과 `/api/library*` 경로를 없앴습니다. Folio는 에이전트의 기억에 집중합니다.

### 업데이트할 때 할 일

- 자료에 담아 둔 글이 필요하면 업데이트하기 전에 옮겨 두세요. 글은 DB 표 `app.library_docs`에 그대로 남지만 화면과 API로는 더 볼 수 없습니다.

## [0.3.0] - 2026-12-24

첫 공개 릴리스입니다.

### 추가

- 명령 하나로 설치: 릴리스마다 `folio-selfhost.tar.gz`와 amd64·arm64 이미지(`ghcr.io/kmgeon/folio-*`)가 올라갑니다. 소스에서 빌드하지 않아도 됩니다.
- `setup.sh`가 업데이트 전에 DB를 `backups/`에 백업하고, 더 낮은 버전으로 덮어쓰는 것을 막습니다.
- 돌고 있는 버전을 **관리 > 설정** 아래와 `/api/health`에서 볼 수 있습니다.
- Google 키 없이 아이디·비밀번호로 로그인합니다.
- 정리와 검색에 쓰는 AI를 설정 화면에서 고릅니다 (OpenAI · Anthropic · Gemini · Voyage).

### 바뀜

- `selfhost/`만으로 설치됩니다. 개인 서버용 배포 파일과 1Password 설정은 저장소에서 뺐습니다. 비밀값은 `setup.sh`가 만드는 `.env` 한 곳에만 있습니다.

### 업데이트할 때 할 일

- 이전에 저장소를 받아 `selfhost/setup.sh`로 띄웠다면 `git pull && ./setup.sh`를 그대로 쓰면 됩니다. `.env`와 기억은 이어집니다.
