---
name: remember
description: 사용자가 "기억해", "틀렸어, 이제 X야", "앞으로는 Y로 해"라고 하면 folio-memory에 기록한다. 몇 분 뒤 서버 드림이 주제 페이지에 반영한다.
---

1. 기억할 사실을 한 문장으로 정리한다. 저장소 이름과 날짜(YYYY-MM-DD 기준)를 넣는다. 비밀값은 넣지 않는다.
2. MCP 도구 `memory_remember`를 `text`, `said_by_user`(사용자가 직접 한 말이면 `true`, 네가 정리하거나 짐작한 것이면 `false`), 알면 `repo`로 부른다.
3. MCP를 못 쓰면 이 스킬 폴더에서 두 칸 위의 `bin/folio-memory`를 쓴다: `python3 <플러그인 폴더>/bin/folio-memory remember "<문장>" --repo <저장소>`. 네가 정리하거나 짐작한 것이면 `--inferred`를 붙인다.
4. "저장함" 또는 "이미 있음"을 한 줄로 알린다.
