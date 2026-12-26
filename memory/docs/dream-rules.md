# 드림 규칙 — 지우지 않고 버전으로 (2026-12-20, 최종 확정판)

지금 mem0-consolidate(12·18시)는 비슷한 기억 중 최신 1개만 남기고 나머지를 **삭제**한다. 새 드림은 **아무것도 지우지 않는다.**

## 원칙
1. 원본(에피소드)은 안 바뀐다. 드림은 2계층 페이지만 다시 쓴다.
2. 페이지를 고칠 때마다 version +1, 이전 Current는 `memory_page_history.previous_current`에 남는다.
3. "예전엔?"은 history, "지금은?"은 Current. 잘못 고친 건 이전 버전으로 되돌린다.
4. 끝난 일은 `status = done`, 합쳐진 페이지는 `status = merged + merged_into`로 바꾸고 **같은 트랜잭션에서 해당 페이지의 `memory_chunks`를 삭제**해 검색에서 뺀다 (전체 재색인도 `status <> 'merged'`만 대상).
5. Current의 바뀔 수 있는 사실엔 문장마다 "(YYYY-MM-DD 기준)"을 붙인다. 조각 날짜는 페이지를 고친 날이지 사실의 날이 아니다.

## 페이지 종류 (4종)
| 종류 | 무엇 | 예 |
|---|---|---|
| work | 프로젝트·저장소의 지금도 유효한 사실·결정·결론, 상태 | `work/folio-ai-deploy`, `work/acme-admin-order` |
| entity | 사람·회사·서비스·기기, **나 포함** | `entity/me`, `entity/voyage-ai`, `entity/macmini` |
| playbook | 일하는 방법·절차·사이트 사용법 | `playbook/oracle-ssh`, `playbook/folio-deploy` |
| reference | 개념·조사 자료·학습 정리 | `reference/agent-memory-landscape`, `reference/aws-saa` |

근거: 오라클 mem0 실측 (2026-12-20, Aside 사본 2,372건 제외 13,876건) — `project_knowledge` 6,584 · `decisions_and_constraints` 6,084 → `work` / `workflows` 3,030 → `playbook` / `problems_and_fixes` 2,766 중 일회성 2,021 → `kept` 노트(반복·구조적 결론만 `work`·`playbook`) / `preferences` 1,569 → 1계층 `USER` + `entity/me`.

### 경계 및 범위 규칙
- 내가 만드는 것 = `work`, 남이 만든 걸 쓰는 것 = `entity`
- "무엇인가" = `entity`, "어떻게 하나" = `playbook`
- 프로젝트 결정에 쓰인 조사 → 결론은 `work`, 자료는 `reference`
- 모르겠으면 `work`
- **`entity/me` 범위 (확정 R1)**: 반드시 `profile = 'personal'`에 두고 **공용(`NULL`) 승격을 금지**한다 (연락처·주소 등 개인정보 유출 차단). 여러 프로필에 공통으로 필요한 선호·성향은 1계층 `USER`에만 둔다.

### 페이지 크기 및 분할 규칙 (확정 R3)
- `work` 페이지 = **프로젝트 × 주제** (프로젝트당 한 장 아님). `slug = "프로젝트-주제"`, 대표 `repo` 열도 함께 기록.
- `Current`가 6,000자를 넘으려 하면 드림이 **`page_split` 카드**를 낸다 (나눌 새 페이지 목록·내용 + 원래 페이지를 허브로 둘지 `merged`로 접을지). 드림이 끝나면 바로 반영된다. 모델이 6,000자를 넘는 본문을 써 오면 그 노트는 `held`로 두고 다음 드림에서 다시 나누게 한다.
- 문제·해결 같은 일회성 이력은 페이지에 넣지 않고 노트에 `kept`로 둔다. 페이지엔 지금도 유효한 결론·구조적 제약만 남긴다.

## 노트 처리 표시 (`memory_episode_marks`) — 진행 번호 대신
| 표시 | 뜻 | 기본 검색 | 다음 드림 |
|---|---|---|---|
| (없음) | 아직 안 봄 | 나옴 | 읽음 |
| `held` | 확신 없어 보류 | 나옴 | 다시 읽음 |
| `kept` | 페이지에 넣을 게 없는 일회성 기록 | 나옴 (**`page`보다 순위 감점 · 날짜 표시**: 확정 R2) | 안 읽음 |
| `used` | 페이지에 반영됨 (또는 페이지가 더 새 사실을 가짐) | 숨김 (검색에서 이 노트가 맞으면 담은 페이지가 대신 나옴, 리랭커는 노트 글을 근거로 같이 봄) | 안 읽음 |

- 한 노트에 `used`와 `held`/`kept`는 공존할 수 없다 (DB 트리거 차단). `held` 노트를 `used`나 `kept`로 전환할 때는 기존 `held` 행을 먼저 지우고 새 표시를 넣는다.
- 번호 하나(`dreamed_through`)로 하면 늦게 저장된 노트가 건너뛰어지고, 보류를 표현할 수 없고, 일회성 기록이 사라진다 (2차 리뷰 A1~A3).

## 드림 한 번의 순서 (프로필 하나)
```
1. 읽을 노트: 표시 없음 + held  (used·kept 제외)
2. 노트마다 판단:
   a. 새 사실        → 페이지 Current에 추가 (6,000자 초과 시 page_split 카드) → used
   b. 바뀐 사실      → Current 고침, history.change에 "A → B (언제, 근거)" → used
   c. 이미 있는 사실 → 손대지 않음                                         → used (근거로 연결)
   d. 확신 없음      → 고치지 않음                                         → held
   e. 일회성 기록    → 페이지에 넣지 않음                                  → kept
3. 바꿀 페이지의 조각 임베딩을 먼저 받아 둔다 (Voyage)
4. 한 트랜잭션: 페이지 version+1 · history · 조각 교체(merged면 조각 삭제) · 기존 held 삭제 후 marks 저장
   (임베딩 실패 시 이 프로필 드림 전체를 다음으로 미룸 → 새 사실이 노트에서도 페이지에서도 안 보이는 틈이 없다)
```

## 자동 반영 vs 사람 승인
| 변경 | 처리 |
|---|---|
| 페이지 Current 추가·수정 (a·b) | 자동 반영 (`history`로 되돌릴 수 있음) |
| 페이지 합치기 (`page_merge`) · 나누기 (`page_split`) · 종류/이름 바꾸기 (`page_edit`) | 카드 → 드림 직후 자동 반영 |
| 1계층 브리프 칸 수정 (`brief_edit`, `scope` = `shared` 또는 에이전트 이름, 칸마다 6,000자 이하) | `shared` 칸 카드 → **사람 승인**, 에이전트 칸 카드 → **바로 반영** (2026-12-21). **`personal` 프로필 드림만**(확정 C4), **서로 다른 노트 5개 이상**이 근거일 때만 만든다. 예전 판은 `memory_briefs`에 남음 |
| 프로필 → 공용 승격 (`promote_shared`) | 카드 → 자동 반영 (`entity/me` 승격 불가: R1) |

2026-12-21부터 mem0 Dream처럼 **카드도 승인 없이 반영**한다 (`MEMORY_DREAM_AUTO_APPLY`, 기본 켜짐. 끄면 예전처럼 웹에서 승인).
- **공용 칸 브리프 카드만 예외**: 공용 칸은 주인에 대한 것이고 모든 에이전트가 매 세션 따르는 지침이라 웹 `/dream`에서 사람이 승인해야 반영한다.
  에이전트 칸(`macbook` 등)은 그 에이전트가 자기 CLAUDE.md처럼 관리하므로(`memory_brief_update`) 드림 카드도 바로 반영한다.
  - 드림은 노트마다 남긴 에이전트(`agent=`)를 보고, 한 기기에만 맞는 것은 그 칸에 쓴다.
  - 드림은 지금 브리프 칸(공용 + 에이전트마다) 본문과, 가까운 페이지마다 그 페이지에 쓰인 최근 노트 id(최대 20개)를 보고 카드를 쓴다. 기존 문장은 남기고 바뀐 줄만 고친다.
  - 카드에는 근거 노트 id(`evidence_episode_ids`)가 들어간다. 실제로 있는 이 계정 `personal` 노트가 5개(`BRIEF_MIN_EVIDENCE`) 미만이면 버린다. 없는 id는 세지 않는다.
  - 카드의 `base_version`은 만들 때의 브리프 판 번호다. 승인(자동 반영) 전에 사람이나 에이전트가 그 칸을 고쳤으면 `stale`로 닫고 덮어쓰지 않는다.
- 카드 내용은 kind마다 정해진 모양(`providers/llm/schemas.py`의 `CARD_PAYLOADS`)을 따라야 한다. 드림은 모양이 틀린 카드를 버리고, 반영 때도 다시 검사해 틀리면 `invalid`로 닫는다.
- 임베딩 실패 같은 일시 오류는 `pending`으로 두고 다음 드림에서 다시 반영한다.
- **고정(`memory_pages.pinned`)**: mem0의 `immutable`. 고정한 페이지는 드림이 고치지 않고(그 노트는 `kept`), 그 페이지를 건드리는 카드는 만들지도 반영하지도 않는다. 웹 페이지 화면의 "고정" 단추 또는 `POST /pages/{id}/pin|unpin`.
- 되돌리기: 페이지는 `memory_page_history`, 브리프는 `memory_briefs`의 예전 판.

카드 승인 때 `base_version`이 지금 `version`과 다르면 반영하지 않고 다시 제안. 공용에 같은 `(type, slug)`가 있으면 승격 대신 `page_merge` 카드로 바꾼다.

## 실행 단위
- `dream_runs.profile`로 프로필마다 한 실행. 같은 `(계정, 프로필)`은 동시에 하나 (유일 색인).
- `profile`이 `NULL`인 실행 = 기존 주간 분석(하네스 카드: 규칙·훅·스킬·에이전트 제안). 둘은 별개로 돈다.
- `memory_remember`("틀렸어, 이제 X야")가 들어오면 그 프로필 드림을 몇 분 뒤로 예약 (같은 `dedupe_key`로 묶임).

## 추출 (원문 → 노트)
- 세션이 30분쯤 조용해진 뒤 한 번 (`memory_jobs.run_after`를 미룸). 중간 조각의 미확정 제안을 사실로 적지 않기 위해.
- 진행은 `memory_session_extracts.through_line_uuid` (행동 기록 줄 uuid). 세대가 바뀌어 같은 파일을 0부터 다시 받아도 이미 만든 노트는 다시 안 만든다.
- 노트 `idempotency_key = 'note:' + session_id + ':' + 근거 첫 줄 uuid`. 같은 줄을 첫 근거로 둔 노트가 여럿이면 둘째부터 `':' + 순번`(1부터, 모델이 낸 순서)을 붙인다. 글이 완전히 같은 노트는 하나만 남긴다.
- 한 묶음은 모델에 한 번에 주는 줄들이다. 글자 수(줄 머리 포함)가 `MEMORY_EXTRACT_INPUT_CHARS`(기본 60,000자)를 넘지 않게 앞에서부터 자른다. 줄 하나가 그보다 길면 그 줄만 따로 간다. 줄마다 8,000자까지 준다 (SDK가 저장하는 길이).
- 묶음마다 임베딩을 먼저 받고 노트·조각·진행 위치를 한 트랜잭션에 쓴다. 실패하면 그 묶음은 아무것도 남지 않고, 앞 묶음의 진행은 남는다.
- AI 회사가 입력이 길다고 거절하거나 답이 잘리면, 같은 크기로 다시 보내지 않고 묶음을 반으로 나눠 다시 묻는다. 줄 하나로도 안 되면 작업이 실패한다. 회사마다 거절을 알아보는 조건은 `providers/`의 회사별 파일에 있다.

## 가리기 (비밀값·개인정보가 들어간 경우)
```
redact 작업 (한 트랜잭션, set local folio.redact='on')
 1. 에피소드 body 교체 + redacted_at · 이유
 2. 그 에피소드의 조각 지우고 다시 만듦
 3. marks로 연결된 페이지와 거기서 이어진 페이지(merged_into · 같은 card_id로 나뉜 것)의 title · summary · current,
    history.change · previous_current에서 같은 문구 가림 → 살아 있는 페이지는 조각 다시 만듦
 4. 이 메모를 읽은 runs의 summary, 이어진 cards와 pending cards 전부, 메모보다 나중에 쓴 briefs · standups에서도 가림
 5. 세션 원문 파일은 기존 서버 가리기 경로로
```

## 지우기 (계정 삭제 · 프로필 통째 삭제)
- `purge` 작업만 `set local folio.purge='on'` 안에서 에피소드를 지울 수 있다. 다른 경로의 삭제·TRUNCATE는 DB가 거부.

## P4 구현 시 정할 것
- 프로필별 드림 실행 주기, 드림 지시문(프롬프트) 본문
