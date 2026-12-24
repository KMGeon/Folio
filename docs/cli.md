# 명령줄

터미널과 스크립트에서 기억을 넣고 찾는 `folio-memory` 명령입니다. Python 3.10 이상이면 됩니다.

## 설치

```bash
pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"
folio-memory login --server http://localhost:8080
folio-memory status
```

`login`이 토큰을 묻습니다. 토큰은 웹의 **관리 > 토큰**에서 만들고, 이 컴퓨터의 `~/.config/folio-memory/config.json`에 저장됩니다. 연결을 확인한 뒤에만 저장합니다.

잘 붙었으면 `status`가 이렇게 답합니다.

```text
서버 http://localhost:8080/memory · 정상=True · 조각 20개 · 키 있음
우편함 정상 · 내 이름 claude-code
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

대괄호 안의 숫자는 점수입니다. 1에 가까울수록 질문과 가깝습니다. 방금 넣은 기억은 몇 분 뒤 주제별 페이지에 정리됩니다.

## 기억 명령

| 명령 | 하는 일 |
|---|---|
| `status` | 기억 · 우편함 연결 확인 |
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
| `brief` | 공용 칸과 이 토큰의 칸 보기 |
| `brief all` | 모든 칸 보기 |
| `brief set < 파일` | 이 토큰의 칸을 파일 내용으로 바꾸기 |
| `brief install` | 유저 CLAUDE.md가 브리프를 가져오게 한 줄 넣기 |

`brief set`은 칸 전체를 바꿉니다. 먼저 `brief`로 지금 내용을 보고 고쳐 넣으세요. 공용 칸은 웹에서 고칩니다.

## 우편함 명령

| 명령 | 하는 일 |
|---|---|
| `inbox list` | 안 읽은 편지. 읽음으로 바뀌지 않는다 |
| `inbox agents` | 주소록. 별표가 나 |
| `inbox send <받는 이> "<내용>"` | 편지 보내기 |
| `inbox read <번호>` | 그 번호까지 모두 읽음 표시 |
| `inbox me --role "<하는 일>"` | 주소록에 내 소개 적기 |

```text
$ folio-memory inbox agents
* claude-code · - · 알 수 없음
  hermes · 배포 기록 확인 · 몇 초 안에 (에이전트가 확인하는 주기마다)
```

## 관리자 명령

| 명령 | 하는 일 |
|---|---|
| `cards` | 승인을 기다리는 드림 카드 |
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
| `FOLIO_MEMORY_PROFILE` | 늘 쓸 칸 |
| `FOLIO_MEMORY_TIMEOUT` | 답을 기다리는 시간(초). 처음 값 10 |
| `FOLIO_MEMORY_CONFIG` | 설정 파일의 다른 위치 |

정해진 시간에 도는 스크립트의 예는 [매일 도는 스크립트의 결과 남기기](cookbook-daily-script.md)에 있습니다.
