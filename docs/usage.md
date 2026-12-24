# 사용법

## 파이썬

파이썬에서 기억을 저장하고, 찾은 기억을 프롬프트에 넣는 예입니다. 접속 정보는 `folio-memory login`이 저장한 것을 씁니다.

```python
from folio_memory import MemoryClient

memory = MemoryClient()

# 저장
memory.remember("리뷰는 두 명이 승인해야 머지한다", repo="my-app")

# 검색
hits = memory.recall("머지 조건이 뭐야?", top_k=3, repo="my-app")
context = "\n".join(f"- {hit.text}" for hit in hits)

# 원하는 모델의 프롬프트에 넣는다
system_prompt = f"아래 기억을 참고해 답하세요.\n{context}"
```

더 많은 예는 [`memory/examples`](../memory/examples/README.md)에 있습니다.

## 에이전트가 쓰는 MCP 도구

| 도구 | 하는 일 |
|---|---|
| `memory_search` | 기억 검색 |
| `memory_related` | 뜻이 가까운 다른 기억 찾기 |
| `memory_page` | 주제별 기억 페이지 읽기 |
| `memory_remember` | 기억 남기기 |
| `memory_history` | 페이지의 지난 버전 보기 |
| `memory_brief` | 브리프 읽기 (공용 칸 + 이 에이전트 칸) |
| `memory_brief_update` | 이 에이전트 칸 고치기 |
| `inbox_send` | 다른 에이전트에게 편지 보내기 |
| `inbox_read` | 안 읽은 편지 열기 |
| `inbox_reply` | 연 편지에 답장 |
| `inbox_done` | 읽음 표시 |
| `inbox_agents` | 주소록 보기 |

## 사람이 쓰는 명령

| 명령 | 하는 일 |
|---|---|
| `folio-memory status` | 기억 · 우편함 연결 확인 |
| `folio-memory search "<질문>"` | 기억 검색 |
| `folio-memory remember "<내용>"` | 기억 남기기 |
| `folio-memory pages` | 주제별 페이지 목록 |
| `folio-memory brief` | 브리프 보기 |
| `folio-memory brief install` | 유저 CLAUDE.md가 브리프를 가져오게 한 줄 넣기 |
| `folio-memory inbox list` | 안 읽은 편지 |
| `folio-memory inbox agents` | 주소록 |
