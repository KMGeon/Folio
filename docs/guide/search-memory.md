# 기억 찾기

플러그인은 질문마다 관련 기억을 저절로 붙입니다. 더 깊이 찾고 싶을 때 아래 방법을 씁니다. 안에서 무슨 일이 일어나는지는 [검색이 도는 방식](search.md)에 있습니다.

## 말로 찾기

- "지난주에 이 프로젝트에서 뭘 정했지?"
- "결제 타임아웃 예전엔 몇 초였어?"
- "folio에서 배포 순서를 찾아 줘"

## 웹에서 물어보기

**기억** 화면을 열고 궁금한 것을 적으면 한 문장으로 답합니다. 다른 화면에서는 위쪽 줄의 **기억에 물어보기**에 적으면 됩니다.

- 답 아래에 **근거**가 세 개까지 나옵니다. 누르면 그 페이지나 노트가 열립니다.
- 기억에 없으면 **기억에 없습니다**라고 답합니다. 짐작해서 답하지 않습니다.
- 옛 기억과 새 기억의 말이 다르면 날짜가 늦은 쪽으로 답합니다.
- 물을 때마다 노트 뽑기에 고른 모델을 한 번 부릅니다. 추천 질문은 최근에 바뀐 주제에서 고르고, 많아야 여섯 시간에 한 번 새로 만듭니다.
- 물은 말과 답은 저장하지 않습니다.

## 명령줄로 찾기

> [!NOTE]
> 플러그인만 설치했다면 `folio-memory` 자리에 이것을 씁니다. 플러그인은 터미널에 `folio-memory` 명령을 만들지 않습니다.
>
> - Claude Code: `python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"`
> - Codex: `python3 "$(ls -d "${CODEX_HOME:-$HOME/.codex}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"`
> - Antigravity: 받아 둔 저장소의 `integrations/antigravity` 폴더에서 `python3 bin/folio-memory`

```bash
folio-memory search "배포 언제 하면 안 돼?" -k 3
```

| 옵션 | 뜻 |
|---|---|
| `-k 3` | 결과 개수 (기본 5) |
| `--repo shop` | 이 저장소의 기억을 앞에 둔다 |
| `--type playbook` | 이 종류의 페이지만 |
| `--evidence` | 페이지에 들어간 근거 노트까지 |

## 파이썬으로 찾기

```python
from folio_memory import MemoryClient

memory = MemoryClient()
for hit in memory.recall("머지 조건이 뭐야?", top_k=3, repo="shop"):
    print(f"{hit.score:.2f} {hit.source} · {hit.age_days}일 전")
    print(hit.text)
```

## HTTP로 찾기

```bash
curl -X POST https://folio.example.com/memory/api/memory/recall \
  -H "Authorization: Bearer <토큰>" \
  -H "Content-Type: application/json" \
  -d '{"query":"배포 언제 하면 안 돼?","top_k":3}'
```

결과 하나는 이런 모양입니다. 쓸모 있는 칸만 적었습니다.

```json
{
  "id": "page:3",
  "page": "playbook/shop-deploy",
  "title": "shop 배포 방법",
  "text": "[playbook/shop-deploy] shop 배포 방법\n배포는 금요일에 하지 않는다 …",
  "score": 0.91,
  "score_kind": "rerank",
  "date": "2026-12-20T09:00:00+09:00",
  "age_days": 4,
  "repo": "shop",
  "profile": "personal",
  "evidence": [
    { "id": "episode:12", "text": "금요일 배포는 12월 11일 장애 뒤로 하지 않기로 했다", "date": "2026-12-11T10:00:00+09:00" }
  ]
}
```

`evidence`는 이 페이지에 들어간 노트 가운데 질문에 맞은 것입니다. 페이지 글에서 빠진 날짜나 숫자가 여기에 있습니다. 페이지에 들어가지 않은 노트는 `page`가 `null`이고 `id`가 `episode:`로 시작합니다.

`score_kind`는 `score`가 무엇인지 알려 줍니다. `rerank`는 재정렬 모델이 매긴 관련도이고, `rank`는 찾은 순위로만 만든 값이라 관련도로 읽으면 안 됩니다 ([점수와 저절로 넣는 기준](search.md#점수와-저절로-넣는-기준)).

## 페이지를 통째로 읽기

찾은 페이지를 끝까지 읽거나 예전 내용을 볼 수 있습니다.

```bash
folio-memory page playbook shop-deploy
folio-memory history playbook shop-deploy
```

에이전트는 `memory_page`와 `memory_history` 도구를 씁니다. 웹에서는 **페이지** 화면에서 지금 내용, 버전, 근거 노트를 함께 봅니다.

## 원하는 기억이 안 나올 때

1. 고유한 낱말을 넣어 봅니다. 저장소 이름, 오류 코드, 사람 이름이 좋습니다.
2. `--evidence`를 붙여 근거까지 찾습니다.
3. 다른 [칸](profiles.md)에 들어 있는지 봅니다.
4. 방금 한 대화라면 아직 노트로 뽑지 않았을 수 있습니다. [드림이 도는 때](dream.md#언제-도나)를 보세요.
