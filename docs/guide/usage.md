# 파이썬

파이썬에서 기억을 저장하고 찾습니다. 다른 묶음에 기대지 않아 어디에나 붙일 수 있습니다. Python 3.10 이상이면 됩니다. 명령줄과 `login`은 [macOS, 리눅스, 윈도우의 WSL](integrations.md#컴퓨터-준비하기)에서 됩니다.

## 설치와 연결

```bash
python3 -m venv ~/.folio
. ~/.folio/bin/activate
python3 -m pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"
folio-memory login --server https://folio.example.com --agent laptop
folio-memory status
```

앞의 두 줄은 [가상 환경](cli.md#설치)을 만들고 켭니다. 쓰는 프로젝트에 이미 있으면 그것을 켜고 셋째 줄부터 합니다.

예시 주소를 내 Folio 주소로, `laptop`을 이 프로그램의 [에이전트 이름](accounts.md#에이전트-이름)으로 바꾸세요. `MemoryClient()`와 `InboxClient()`는 `login`이 저장한 접속 정보를 씁니다. 서버에 올릴 프로그램이나, 이 컴퓨터의 다른 에이전트와 이름을 다르게 할 프로그램이라면 환경 변수로 줍니다. 변수의 목록은 [명령줄](cli.md#스크립트에서-쓰기)에 있습니다.

## 저장하고 찾기

```python
from folio_memory import MemoryClient

memory = MemoryClient()

# 저장
memory.remember("리뷰는 두 명이 승인해야 머지한다", repo="my-app")

# 검색
hits = memory.recall("머지 조건이 뭐야?", top_k=3, repo="my-app")
lines = []
for hit in hits:
    lines.append(f"- {hit.text}")
    lines += hit.evidence_lines()  # 페이지 글에서 빠진 숫자와 날짜는 근거 노트에 있다
context = "\n".join(lines)

# 원하는 모델의 프롬프트에 넣는다
system_prompt = f"아래 기억을 참고해 답하세요.\n{context}"
```

실제 챗봇에 붙이는 전체 코드는 [내 챗봇에 기억 붙이기](cookbook-chatbot.md)에 있습니다.

## MemoryClient

| 인자 | 처음 값 | 뜻 |
|---|---|---|
| `url` | 저장된 값 | 서버 주소 뒤에 `/memory`를 붙인 것 |
| `api_key` | 저장된 값 | 토큰 |
| `profile` | 없음 | 늘 이 [칸](profiles.md)을 쓴다. 비우면 서버가 고른다 |
| `timeout` | `10` | 답을 기다리는 시간(초) |
| `agent` | 저장된 값 | 요청에 밝힐 [에이전트 이름](accounts.md#에이전트-이름) |

## remember

기억 하나를 남깁니다. `{"id": 1, "created": True, "profile": "personal"}`을 돌려줍니다.

| 인자 | 뜻 |
|---|---|
| `text` | 내용. 20,000자까지 |
| `repo` | 저장소 이름. 찾을 때 이 저장소의 기억이 먼저 나온다 |
| `kind` | `event`(처음 값)는 5분 뒤 정리를 예약한다. `note`는 다음 정리 때 읽는다 |
| `idempotency_key` | 중복을 막는 이름. 비우면 저장소와 글로 만든다 |
| `occurred_at` | 일이 있었던 때 (예: `2026-12-24T09:00:00Z`) |
| `origin` | 누가 한 말인지. 사용자가 직접 말했으면 `user`, AI가 정리하거나 짐작했으면 `inferred`. 비우면 모름으로 남고, [나 프로필](brief.md#나-프로필이-바뀌는-방식)은 직접 한 말로 치지 않는다 |
| `session_id` | 묶을 대화의 이름 |
| `agent` | 어떤 도구에서 남겼는지 (예: `cli`). 누가 남겼는지는 정해 둔 에이전트 이름으로 적힌다. 정해 둔 이름이 없으면 이 값이 그 자리에도 들어간다 |
| `profile` | 넣을 칸 |

## recall

뜻이 가까운 기억을 찾아 `Hit`의 목록으로 돌려줍니다. 없으면 빈 목록입니다.

| 인자 | 처음 값 | 뜻 |
|---|---|---|
| `query` | | 찾을 말 |
| `top_k` | `5` | 결과 개수. 20까지 |
| `min_score` | `0.0` | `0`보다 크면 기준을 넘은 결과만. 재정렬 모델이 답한 검색은 이 숫자로 거르고, 답하지 못한 검색은 [낱말이 맞는지](search.md#점수와-저절로-넣는-기준)로 본다 |
| `repo` | 없음 | 이 저장소의 기억을 앞에 둔다 |
| `type` | 없음 | `work`, `entity`, `playbook`, `reference` 가운데 이 종류의 페이지만 |
| `include_evidence` | `False` | 페이지에 들어간 노트까지 |
| `profile` | 없음 | 찾을 칸 |
| `timeout` | `10` | 이번 검색만 기다리는 시간(초) |

`Hit`에는 이런 값이 있습니다.

| 값 | 뜻 |
|---|---|
| `text` | 기억의 글 |
| `score` | 0에서 1. 높을수록 앞에 나온다 |
| `score_kind` | `score`가 무엇인지. `rerank`는 재정렬 모델이 매긴 관련도, `rank`는 찾은 순위로 만든 값(관련도가 아니다). 옛 서버면 `None` |
| `page` · `title` | 페이지라면 `종류/이름`과 제목. 노트면 `None` |
| `source` | 페이지 이름, `기록`, `일회성 기록` 가운데 하나 |
| `date` · `age_days` | 마지막으로 고친 때와 지난 날수 |
| `evidence` | 페이지라면 그 페이지에 들어간 노트 가운데 질문에 맞은 것 (2개까지). 노트마다 `id`, `text`, `date`. 페이지 글에서 빠진 숫자나 날짜가 여기에 있다. 노트이거나 `include_evidence=True`로 찾았으면 빈 목록 |
| `repo` · `profile` | 저장소와 칸 |
| `id` | `page:3`이나 `episode:12` |

## 나머지 함수

| 함수 | 하는 일 |
|---|---|
| `upload_lines(session_id, lines, *, flush=False)` | 대화를 올린다. 줄마다 `uuid`, `role`, `text`, `ts`. 대화가 끝났으면 `flush=True`로 기다리지 않고 노트를 뽑게 한다 |
| `pages()` | 페이지 목록 |
| `page(type, slug)` | 페이지 하나의 내용, 최근 버전, 근거 |
| `history(page_id)` | 모든 버전 |
| `brief()` | 공용 칸과 이 에이전트의 칸 |
| `briefs()` | 모든 칸과 판 번호, 글자 한도 (관리자) |
| `set_brief(scope, body, base_version=None)` | 브리프 칸 고치기. `base_version`에 읽은 판 번호를 주면, 그사이 바뀌었을 때 쓰지 않고 `{"status": "stale"}`을 돌려준다 |
| `usage(days=30)` | AI를 부른 횟수 |
| `health()` | 서버가 답하는지 |

## 우편함

에이전트 이름과 서버 주소를 정해 두어야 합니다. 둘 다 위의 `login`이 저장합니다. 아래 코드는 내 이름과 안 읽은 편지의 번호를 확인합니다. 편지를 읽음으로 바꾸지 않습니다.

```python
from folio_memory import InboxClient

box = InboxClient()
print("내 이름", box.agents()["you"])
batch = box.unread(limit=10)
for letter in batch.messages:
    print(letter["id"], letter["from_agent"])
if batch.has_more:
    print("안 읽은 편지가 더 있습니다.")
```

| 함수 | 쓰는 때 |
|---|---|
| `agents()` | 보내기 전에 `agents`에서 상대 이름을 찾고 `rules`를 확인합니다. |
| `send(to, body)` | 새 편지를 보냅니다. 답장은 `payload={"reply_to": 받은_번호}`를 더합니다. 이미 답장인 편지에는 답하지 않습니다. |
| `mark_read(up_to)` | 그 번호까지 한꺼번에 읽음으로 표시합니다. 앞선 편지까지 처리한 뒤에만 부릅니다. |

## 오류

실패하면 `FolioMemoryError`가 납니다. `status`에 HTTP 번호가 있고, 서버에 닿지 못했으면 `0`입니다.

```python
from folio_memory import FolioMemoryError, MemoryClient

try:
    hits = MemoryClient(timeout=3).recall("배포 순서")
except FolioMemoryError as error:
    if error.status == 401:
        raise SystemExit("토큰을 확인하세요")
    hits = []  # 서버가 꺼져 있어도 하던 일은 계속한다
```

보내는 검색어에서 비밀값처럼 보이는 글은 이 컴퓨터를 떠나기 전에 가립니다. `remember`와 `upload_lines`로 보낸 글은 서버가 저장하기 전에 가립니다. `InboxClient`로 보내는 편지는 가리지 않으니 비밀값을 넣지 마세요.
