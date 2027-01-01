# 내 챗봇에 기억 붙이기

직접 만든 챗봇이 지난 대화를 기억하게 합니다. 파이썬 파일 하나면 됩니다. 어떤 회사의 모델을 쓰든 같습니다.

```mermaid
sequenceDiagram
    participant U as 사용자
    participant B as 내 챗봇
    participant F as Folio
    participant M as 모델
    U->>B: 질문
    B->>F: 관련 기억 찾기
    F-->>B: 기억 몇 개
    B->>M: 기억 + 질문
    M-->>B: 답
    B->>F: 이번 대화 올리기
```

## 준비

1. [명령줄](cli.md#설치)을 설치하고 `folio-memory login`을 마칩니다. 파이썬 묶음이 함께 설치됩니다. 토큰은 쓰던 것을 그대로 넣으면 됩니다. 다만 다른 이름에 [고정한 토큰](accounts.md#토큰에-이름-고정하기)은 쓸 수 없습니다.
2. 챗봇을 돌릴 셸에서 [에이전트 이름](accounts.md#에이전트-이름)을 정합니다. 챗봇이 남긴 기억에 이 이름이 붙습니다.

```bash
export FOLIO_MEMORY_AGENT=research-bot
```

## 전체 코드

`ask_model`만 쓰는 모델에 맞게 바꾸면 됩니다.

```python
import uuid
from datetime import datetime, timezone

from folio_memory import FolioMemoryError, MemoryClient

memory = MemoryClient()
session_id = f"research-bot-{uuid.uuid4()}"  # 대화 하나에 이름 하나


def ask_model(system: str, question: str) -> str:
    """쓰는 모델을 여기서 부른다."""
    return f"(모델의 답) {question}"


def find_memories(question: str) -> str:
    try:
        hits = memory.recall(question, top_k=5, min_score=0.5, timeout=3)
    except FolioMemoryError:
        return ""  # 기억 서버가 꺼져 있어도 대답은 한다
    lines = []
    for hit in hits:
        lines.append(f"- {hit.text}")
        lines += hit.evidence_lines()  # 페이지 글에서 빠진 숫자와 날짜는 근거 노트에 있다
    return "\n".join(lines)


def save_turn(question: str, answer: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    memory.upload_lines(
        session_id,
        [
            {"uuid": str(uuid.uuid4()), "role": "user", "text": question, "ts": now},
            {"uuid": str(uuid.uuid4()), "role": "assistant", "text": answer, "ts": now},
        ],
    )


def chat(question: str) -> str:
    memories = find_memories(question)
    system = "친절하게 답하세요."
    if memories:
        system += f"\n아래는 지난 기억입니다. 오래됐을 수 있으니 날짜를 보고 쓰세요.\n{memories}"
    answer = ask_model(system, question)
    try:
        save_turn(question, answer)
    except FolioMemoryError:
        pass  # 이번 대화만 기억에 남지 않는다
    return answer


print(chat("결제 타임아웃을 몇 초로 하기로 했지?"))
```

## 왜 이렇게 하나

| 고른 것 | 까닭 |
|---|---|
| `upload_lines`로 대화를 올린다 | 서버가 결정과 사실만 뽑아 준다. 무엇을 기억할지 직접 고르지 않아도 된다 |
| `min_score=0.5` | 관련 없는 기억이 섞이면 답이 나빠진다. Claude Code 플러그인은 더 높은 0.7을 쓴다. 재정렬 모델이 없는 서버는 숫자 대신 [낱말이 맞는 기억](search.md#점수와-저절로-넣는-기준)만 준다 |
| `evidence_lines()`를 붙인다 | 페이지는 줄인 글이라 "몇 초" 같은 세부값은 근거 노트에 남아 있다 |
| `timeout=3`과 `except` | 기억은 도움이지 필수가 아니다. 느리면 기억 없이 답한다 |
| `session_id`를 대화마다 새로 | 같은 대화의 줄을 한데 묶어 맥락을 보고 뽑는다 |

## 잘 되는지 보기

바로 확인하려면 기억을 하나 직접 넣고 물어봅니다.

```bash
folio-memory remember "결제 타임아웃은 30초로 한다"
```

올린 대화는 5번 주고받을 때마다, 또는 5분 조용해지면 노트가 됩니다. 자세한 때는 [드림이 도는 때](dream.md#언제-도나)에 있습니다.

## 여러 사람이 쓰는 챗봇이라면

이 예제는 기억을 한 사람의 것으로 봅니다. 손님마다 기억을 나누어야 하는 서비스에는 맞지 않습니다. 한 손님의 말이 다른 손님의 답에 섞일 수 있습니다.
