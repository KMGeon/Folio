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

기억 도구 7개와 우편함 도구 5개가 있습니다. 전체 목록과 붙이는 방법은 [MCP 연결](mcp.md)에 있습니다.

## 사람이 쓰는 명령

`folio-memory` 명령의 설치와 전체 목록은 [명령줄](cli.md)에 있습니다.
