# 명령줄

터미널과 스크립트에서 기억을 넣고 찾는 `folio-memory` 명령입니다. Python 3.10 이상이면 됩니다.

## 설치

```bash
pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"
folio-memory login --server http://localhost:8080
folio-memory status
```

`login`이 토큰을 묻습니다. 토큰은 웹의 **관리 > 토큰**에서 만들고, 이 컴퓨터의 `~/.config/folio-memory/config.json`에 저장됩니다.

## 넣고 찾기

```bash
folio-memory remember "배포는 금요일에 하지 않는다"
folio-memory search "배포 언제 하면 안 돼?"
```

방금 넣은 기억은 몇 분 뒤 주제별 페이지에 정리됩니다.

## 기억 명령

| 명령 | 하는 일 |
|---|---|
| `folio-memory status` | 기억 · 우편함 연결 확인 |
| `folio-memory search "<질문>"` | 기억 검색. `-k 3`으로 개수, `--evidence`로 원문 근거까지 |
| `folio-memory remember "<내용>"` | 기억 남기기. `--repo`로 저장소를 적는다 |
| `folio-memory pages` | 주제별 페이지 목록 |
| `folio-memory page <종류> <이름>` | 페이지 하나 읽기 |
| `folio-memory history <종류> <이름>` | 페이지의 지난 버전 |
| `folio-memory upload <파일>` | 대화 기록 파일 올리기 |
| `folio-memory brief` | 브리프 보기 |
| `folio-memory brief install` | 유저 CLAUDE.md가 브리프를 가져오게 한 줄 넣기 |

## 우편함 명령

| 명령 | 하는 일 |
|---|---|
| `folio-memory inbox list` | 안 읽은 편지 |
| `folio-memory inbox agents` | 주소록 |
| `folio-memory inbox send <받는 이> "<내용>"` | 편지 보내기 |
| `folio-memory inbox read <번호>` | 그 번호까지 읽음 표시 |

## 스크립트에서 쓰기

- 명령 이름 앞에 `--json`을 붙이면 결과를 JSON으로 줍니다: `folio-memory --json search "배포"`.
- 접속 정보는 환경 변수로도 줄 수 있습니다. 저장된 설정보다 먼저 읽습니다.

| 환경 변수 | 뜻 |
|---|---|
| `FOLIO_MEMORY_URL` | 서버 주소 뒤에 `/memory`를 붙인 기억 주소 |
| `FOLIO_MEMORY_SERVER_URL` | 서버 주소. 우편함에 필요 |
| `FOLIO_MEMORY_API_KEY` | 토큰 |
