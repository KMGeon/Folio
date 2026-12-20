---
name: search
description: 예전 결정·설정·방법을 물을 때 folio-memory를 깊게 검색한다 ("예전에 어떻게 했지", "그거 어디 있더라", "예전엔 뭐였어?").
---

1. MCP 도구 `memory_search`를 `query`, `top_k`(기본 10), 알면 `repo`로 부른다.
2. 결과에 페이지(`page`)가 있으면 `memory_page`로 전체 본문을 읽는다.
3. "예전엔?" 질문이면 `memory_history`로 이전 버전을 본다.
4. 답할 때 출처(페이지 이름 또는 날짜)를 함께 적는다. 날짜가 오래된 기억은 지금도 맞는지 확인을 권한다.
