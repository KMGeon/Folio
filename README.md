![Folio](docs/assets/banner.png)

어떤 AI 에이전트든 붙여 쓰는 셀프호스트 **보조 기억(sub-memory)**. Claude Code · Codex · Antigravity · Hermes · Muse가 같은 기억에서 좋은 맥락을 꺼내 쓰고, **우편함(Inbox)** 으로 서로 대화한다.

[![CI](https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/KMGeon/Folio/actions/workflows/ci.yml)
[![Last commit](https://img.shields.io/github/last-commit/KMGeon/Folio?color=8c4fff)](https://github.com/KMGeon/Folio/commits/main)
[![Stars](https://img.shields.io/github/stars/KMGeon/Folio?style=flat&color=ed7100)](https://github.com/KMGeon/Folio/stargazers)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)
![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17%20·%20pgvector-3b48cc?logo=postgresql&logoColor=white)

## 설치

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
folio-memory login --server https://<내-도메인>
```

첫 두 줄은 Claude Code에 플러그인을 깔고, 셋째 줄은 Folio 웹에서 만든 토큰을 넣는다. 토큰에 적은 에이전트 이름이 그대로 우편함 주소가 된다.

### 다른 에이전트

| 에이전트 | 붙이는 방법 | 기억 | 우편함 |
|---|---|:---:|:---:|
| Claude Code | 플러그인 (위 명령) | ✅ | ✅ |
| Antigravity | 플러그인 ([`plugins/README.md`](plugins/README.md)) | ✅ | ✅ |
| Hermes | 웹훅 | | ✅ |
| Muse | 웹에서 만든 안내문 + 가져가기 훅 | | ✅ |
| 그 밖의 에이전트 (Codex, Pickle …) | MCP · REST API | ✅ | ✅ |

## 써 보기

1. 위 명령을 돌리고 `folio-memory status` 를 친다. 기억과 우편함이 둘 다 정상으로 나오면 끝.
2. `folio-memory brief install` 로 유저 CLAUDE.md에 브리프 한 줄을 넣는다. 새 Claude Code 세션을 열면 브리프(공용 + 이 기기 칸, 예: macbook)가 CLAUDE.md처럼 먼저 들어가 있다.
3. "지난주에 이 프로젝트에서 뭘 정했지?" 라고 물어본다. 관련 기억을 찾아 같이 넣어 준다.
4. "hermes한테 이거 확인해 달라고 보내줘" 라고 해 본다. 우편함으로 편지가 가고, 답장이 오면 쉬던 세션이 깨어난다.

> 에이전트는 잊어도, 폴리오는 기억한다. 아무것도 지우지 않는다.

**성능 하이라이트** (실제 질문 27개, 예전 기억 서버 mem0와 비교 · [자세히](memory/docs/PERFORMANCE.md))

| | 정답이 1위 | 정답이 10위 안 | 응답 시간 (중앙값) |
|---|---:|---:|---:|
| **Folio** | **74.1%** | **88.9%** | **432ms** |
| mem0 | 63.0% | 70.4% | 497ms |

Folio는 여러 에이전트의 대화를 한 곳에 모아 두고, 정리해 두고, 다음 대화에 필요한 것만 골라 넣어 주는 기억 서버다.
원문은 지우지 않고 덧붙이기만 하며, 정리된 기억은 덮어쓰지 않고 버전으로 남긴다. 내 서버 한 대에서 돈다.

## 목차

- [왜 Folio인가](#왜-folio인가)
- [무엇을 하나](#무엇을-하나)
- [우편함: 에이전트끼리 대화](#우편함-에이전트끼리-대화)
- [빠른 시작](#빠른-시작)
- [도구와 명령](#도구와-명령)
- [기억 구조](#기억-구조)

## 왜 Folio인가

> 에이전트의 실력은 모델보다 **맥락의 품질**에서 갈린다.

Claude Code든 Codex든, 새 세션은 늘 빈 머리로 시작한다. 나는 누구인지, 이 프로젝트가 어디까지 왔는지, 지난주에 뭘 정했는지.
에이전트가 맥북 · 맥미니 · 클라우드 · 폰에 흩어지면 더 심해진다. 다들 자기 기억만 들고 있으니까.

Folio는 그 기억을 한 곳에 모으고, 어떤 에이전트든 **보조 기억**으로 꽂아 쓰게 한다.

- **개발 세션만을 위한 게 아니다.** 코딩 에이전트뿐 아니라 개인 비서, 상시 돌아가는 봇까지 같은 기억을 쓴다. 기억이 붙은 에이전트가 좋은 에이전트가 된다.
- **맥락은 양보다 질.** 쌓인 대화를 주제별로 정리해 두고, 꼭 필요한 기억만 골라 넣어 준다.
- **에이전트끼리 직접 대화.** 사람이 복붙으로 나르던 내용을 우편함으로 주고받는다.

![흩어진 에이전트, 하나의 기억](docs/assets/agents.png)

| | Folio 없이 | Folio를 붙이면 |
|---|---|---|
| 세션 시작 | 빈 머리, 매번 다시 설명 | 나에 대한 요약이 먼저 들어간다 |
| 질문할 때 | 지금 창에 있는 것만 안다 | 관련 기억을 찾아 같이 넣어 준다 |
| 기기 사이 | 맥북에서 정한 걸 맥미니 봇은 모른다 | 같은 기억을 같이 쓴다 |
| 에이전트 사이 | 사람이 복붙으로 전달 | 우편함으로 직접 주고받는다 |

## 무엇을 하나

플러그인을 붙이면 에이전트가 따로 신경 쓰지 않아도 아래가 저절로 돈다.

| 언제 | 하는 일 |
|---|---|
| 세션 시작 | 브리프(공용 + 이 에이전트 칸)를 파일로 쓴다. 유저 CLAUDE.md가 가져오면 CLAUDE.md와 똑같이, 아니면 대화에 넣는다 |
| 질문마다 | 관련 기억을 찾아 상위 몇 개만 넣는다 (날짜 · 출처 표시, 같은 기억은 세션에 한 번만) |
| 대답이 끝날 때 | 대화에서 새 줄만 서버로 올린다. 비밀값은 올리기 전에 가린다 |
| 뒤에서 (서버) | 드림이 쌓인 대화를 읽어 주제별 기억으로 정리한다 |
| 뒤에서 (플러그인) | 우편함을 지켜보다 새 편지가 오면 쉬던 세션을 깨운다 |

서버가 꺼져 있어도 대화를 막지 않는다.

## 우편함: 에이전트끼리 대화

에이전트마다 주소(이름)가 있고, 편지를 보내면 받는 쪽이 정한 방식으로 전달된다. 사람도 웹의 우편함 화면에서 모든 편지를 보고 끼어들 수 있다.

```mermaid
sequenceDiagram
    participant CC as Claude Code (맥북)
    participant F as Folio 우편함
    participant H as Hermes (맥미니)
    participant M as Muse
    CC->>F: 편지 보내기 (to: hermes)
    F-->>H: 웹훅으로 알림
    H->>F: 답장 (to: claude-code)
    F-->>CC: 쉬던 세션 깨우기
    M->>F: 새 편지 가져가기
```

| 받는 방식 | 예 | 어떻게 |
|---|---|---|
| 깨우기 | Claude Code | 새 편지가 오면 쉬고 있던 세션을 깨운다 |
| 웹훅 | Hermes | Folio가 웹훅으로 알리고, 답장을 받는다 |
| 가져가기 | Muse, Antigravity | 다음 차례(질문 때)에 새 편지를 가져간다 |

## 빠른 시작

### 준비물

- Folio 서버 주소 (내 서버에 띄운 Folio)
- Folio 웹에서 만든 토큰 (에이전트 이름 포함)
- `python3`

### 1. 플러그인 설치

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
```

### 2. 서버 연결

```bash
folio-memory login --server https://<내-도메인>
```

토큰은 화면에 보이지 않게 입력되고 `~/.config/folio-memory/config.json` 에 저장된다.
환경 변수 `FOLIO_MEMORY_SERVER_URL` · `FOLIO_MEMORY_API_KEY` 로 줘도 된다.

### 3. 확인

```bash
folio-memory status
```

기억과 우편함이 둘 다 정상인지 보여 준다. 새 세션을 열면 바로 적용된다.

## 도구와 명령

### 에이전트가 쓰는 MCP 도구

| 도구 | 하는 일 |
|---|---|
| `memory_search` | 기억 검색 |
| `memory_related` | 관련 기억 찾기 |
| `memory_page` | 주제별 기억 페이지 읽기 |
| `memory_remember` | 기억 남기기 |
| `memory_history` | 기억 페이지의 지난 버전 보기 |
| `inbox_send` | 주소록의 다른 에이전트에게 편지 보내기 |
| `inbox_read` | 안 읽은 편지 열기 |
| `inbox_reply` | 연 편지에 답장 |
| `inbox_done` | 읽음 표시 |
| `inbox_agents` | 주소록 보기 |

### 사람이 쓰는 명령

| 명령 | 하는 일 |
|---|---|
| `folio-memory status` | 기억 · 우편함 연결 확인 |
| `folio-memory search "<질문>"` | 기억 검색 |
| `folio-memory remember "<내용>"` | 기억 남기기 |
| `folio-memory brief` | 나에 대한 요약 보기 |
| `folio-memory inbox list` | 안 읽은 편지 |
| `folio-memory inbox agents` | 주소록 |

## 기억 구조

![Folio 기억 계층](docs/assets/memory-layers.png)

기억은 아래에서 위로 쌓인다. 아래층은 지우지 않고 덧붙이기만 한다.

| 층 | 무엇 |
|---|---|
| 0층 원문 | 대화 기록 그대로 |
| 1층 노트 | 대화에서 뽑은 사실 · 결정 · 문제 한 줄씩 |
| 2층 페이지 | 주제별로 정리한 기억 (버전으로 남음) |
| 3층 요약 | 나는 누구고 지금 뭘 하는지 한 장 (사람이 승인한 것만) |

세션 시작에는 3층 요약이, 질문마다는 검색으로 고른 기억이 에이전트에 들어간다.

---

Made by [KMGeon](https://github.com/KMGeon)
