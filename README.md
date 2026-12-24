![Folio](docs/assets/banner.png)

어떤 AI 에이전트든 붙여 쓰는 셀프호스트 **보조 기억(sub-memory)**. Claude Code · Codex · Antigravity · Hermes · Muse가 같은 기억에서 좋은 맥락을 꺼내 쓰고, **우편함(Inbox)** 으로 서로 대화한다.

[![CI](https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/KMGeon/Folio/actions/workflows/ci.yml)
[![Last commit](https://img.shields.io/github/last-commit/KMGeon/Folio?color=8c4fff)](https://github.com/KMGeon/Folio/commits/main)
[![Stars](https://img.shields.io/github/stars/KMGeon/Folio?style=flat&color=ed7100)](https://github.com/KMGeon/Folio/stargazers)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)
![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17%20·%20pgvector-3b48cc?logo=postgresql&logoColor=white)

## 설치

### 1. 내 서버 띄우기

Docker(compose v2)와 AI 회사 키 하나(OpenAI나 Gemini)가 있으면 됩니다.

```bash
git clone https://github.com/KMGeon/Folio.git
cd Folio/selfhost
./setup.sh
```

끝나면 주소(`http://localhost:8080`)와 설치 코드가 나옵니다. 그 코드로 관리자 계정을 만들고, **관리 > 설정**에서 AI 키와 모델을 고릅니다.
다른 기기나 인터넷에서 쓰기, 업데이트, 백업은 [`selfhost/README.md`](selfhost/README.md)에 있습니다.

### 2. Claude Code 붙이기

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d ~/.claude/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server <내 Folio 주소>
```

셋째 줄은 웹의 **관리 > 토큰**에서 만든 토큰을 묻습니다. 토큰에 적은 에이전트 이름이 그대로 우편함 주소가 됩니다.
Claude Code 안에서는 `folio-memory`만 쳐도 됩니다. 아래 예시도 그렇게 적었습니다.

> 대화와 기억의 글은 정리와 검색을 위해 **고른 AI 회사로 전송됩니다**. 올리지 않을 폴더는 `FOLIO_MEMORY_SKIP_DIRS=/경로1:/경로2`로 정합니다.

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

**성능 하이라이트** · 공개 시험지 LoCoMo(질문 1,540개)에서 정답률 **82.7%**, Hindsight(88.4%)보다 질문당 넘기는 기억이 1/5, 검색은 13배 빠르다 · mem0 61.0% · [자세히](#성능)

실제 질문 27개, 예전 기억 서버 mem0와 비교 ([자세히](memory/docs/PERFORMANCE.md)):

| | 정답이 1위 | 정답이 10위 안 | 응답 시간 (중앙값) |
|---|---:|---:|---:|
| **Folio** | **74.1%** | **88.9%** | **432ms** |
| mem0 | 63.0% | 70.4% | 497ms |

Folio는 여러 에이전트의 대화를 한 곳에 모아 두고, 정리해 두고, 다음 대화에 필요한 것만 골라 넣어 주는 기억 서버다.
원문은 지우지 않고 덧붙이기만 하며, 정리된 기억은 덮어쓰지 않고 버전으로 남긴다. 내 서버 한 대에서 돈다. 정리와 검색에 쓰는 AI는 OpenAI · Anthropic · Gemini · Voyage 가운데 고른다.

## 목차

- [왜 Folio인가](#왜-folio인가)
- [무엇을 하나](#무엇을-하나)
- [우편함: 에이전트끼리 대화](#우편함-에이전트끼리-대화)
- [빠른 시작](#빠른-시작)
- [도구와 명령](#도구와-명령)
- [기억 구조](#기억-구조)
- [성능](#성능)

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

[설치](#설치)를 마친 뒤:

### 확인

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
| 3층 요약 | 나는 누구고 지금 뭘 하는지 한 장 (공용 칸은 사람이 승인한 것만, 에이전트 칸은 자동) |

세션 시작에는 3층 요약이, 질문마다는 검색으로 고른 기억이 에이전트에 들어간다.

## 성능

### 공개 시험지: LoCoMo (mem0 · Hindsight와 같은 조건)

긴 대화 10개를 넣고 질문 1,540개를 물었다. 공개 채점 도구 [OmniMemEval](https://github.com/MemTensor/OmniMemEval)로 세 기억 시스템을 같은 조건에서 돌렸다.
답변과 채점은 모두 `claude-haiku-5-5`가 했다. mem0와 Hindsight는 오픈소스판을 같은 맥에서 돌렸다 (2026-12-21).

<p align="center">
<img src="docs/assets/benchmark-locomo-flow.png" alt="LoCoMo 벤치마크 측정 흐름" width="100%">
</p>

| 시스템 | 정답률 | 한 번에 찾기 | 여러 개 엮기 | 시간 | 상식 섞기 | 질문당 넘긴 기억 (토큰) | 검색 시간 (중앙값) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Hindsight | **88.4%** | 94.4 | 82.3 | 84.4 | 66.7 | 45,312 | 7.9초 |
| **Folio** (페이지 + 원문 근거) | **82.7%** | 88.5 | 74.8 | 79.8 | 65.6 | **8,726** | **0.6초** |
| Folio (원문만) | 80.5% | 86.9 | 67.7 | 79.4 | 64.6 | 8,147 | 0.6초 |
| mem0 | 61.0% | 76.2 | 64.9 | 19.3 | 55.2 | 2,885 | 0.2초 |
| Folio (페이지만) | 36.6% | 36.2 | 41.5 | 33.3 | 36.5 | 2,573 | 0.5초 |

<p align="center">
<img src="docs/assets/benchmark-locomo.png" alt="LoCoMo 정답률 · 질문당 토큰 · 검색 시간 비교" width="100%">
</p>

- **Hindsight가 가장 높지만** 질문마다 Folio의 5배가 넘는 기억을 넘기고, 검색은 13배 느리다.
- **Folio는 드림 페이지와 원문 근거를 같이 찾을 때 가장 좋다.** 원문만 찾을 때보다 2.3점 높고, 여러 사실을 엮는 질문에서는 7점 높다.
- **드림 페이지만으로는 부족하다 (36.6%).** 드림이 대화 87만 자를 페이지 18장으로 약 40배 줄이면서 날짜·이름 같은 세부 사실이 빠진다.
- **mem0는 시간 질문이 약하다 (19.3%).** 오픈소스판은 대화 시각을 따로 받지 못해서 "어제"를 기억을 넣은 날 기준으로 풀어 버린다.

> 원 도구의 공개 점수(mem0 77.68, Hindsight 81.99)는 OpenAI 모델로 채점한 클라우드판이라 이 표와 섞어 비교하지 않는다.
> 기억을 정리한 모델은 Folio 드림 `claude-sonnet-5-5`, mem0 `claude-haiku-5-5`, Hindsight `gpt-4.1-mini`이다. 시스템마다 한 번씩만 돌렸으니 1~2점 차이는 흔들림으로 본다.
> 측정 방법, 주의점, 다시 돌리는 법은 [`bench/README.md`](bench/README.md)에 있다.
> 그림 원본: [`docs/assets/benchmark-locomo-flow.drawio`](docs/assets/benchmark-locomo-flow.drawio) (draw.io), 막대그림은 `uv run --with matplotlib python bench/scripts/chart.py bench/results/locomo-2026-12-21.json docs/assets/benchmark-locomo.png`로 다시 만든다.

#### 측정 설정

**공통 (세 시스템 모두 같음)**

| 항목 | 값 |
|---|---|
| 채점 도구 | [OmniMemEval](https://github.com/MemTensor/OmniMemEval) 커밋 `a396a2e` + 우리 패치 [`bench/omnimemeval/omnimemeval.patch`](bench/omnimemeval/omnimemeval.patch) |
| 시험지 | LoCoMo `locomo10.json`: 대화 10개, 회차 272개, 채점 질문 1,540개 (함정 질문 갈래는 원 도구 규칙대로 뺌) |
| 찾기 | 질문마다 기억 **20개** (top-k 20) |
| 답변 | `claude-haiku-5-5`, effort `low`, 원 도구의 답변 지시문 그대로 |
| 채점 | `claude-haiku-5-5`, effort `low`, 원 도구의 채점 지시문 그대로, 질문당 1번 |
| 동시 호출 | 기억 시스템 2개씩, 답변·채점 10개씩 (Hindsight 답변만 분당 토큰 한도 때문에 4개) |
| 기계 | Apple M3 Pro 노트북 (메모리 36GB), 세 시스템 모두 이 맥의 Docker·Python에서 실행 |

**시스템별**

| | Folio | mem0 | Hindsight |
|---|---|---|---|
| 판 | 이 저장소 `memory/` (커밋 `11535d8`) | `mem0ai` 2.2.1 (오픈소스 라이브러리) | Docker `hindsight` v1.3.3 (오픈소스 서버) |
| 저장소 | PostgreSQL 17 + pgvector + pg_bigm (임시 컨테이너) | 같은 컨테이너의 별도 DB, pgvector | 이미지 안의 내장 Postgres |
| 넣는 단위 | 대화 1개 = 프로필 1개, 회차 1개 = 노트 1개 (두 사람 말 + 회차 시각 + 사진 설명), 1,200자 조각으로 나눔 | 사람마다 따로, 메시지 20개씩, `[시각] 내용` | 대화 1개 = 기억 은행 1개, 회차 원문(JSON) + 시각 |
| 기억 정리 모델 | 드림 `claude-sonnet-5-5` | 사실 뽑기 `claude-haiku-5-5` | 사실 뽑기 `gpt-4.1-mini` |
| 임베딩 | `voyage-4-lite` | `BAAI/bge-small-en-v1.5` (맥에서 직접) | `BAAI/bge-small-en-v1.5` (맥에서 직접) |
| 찾기 | 뜻 검색 + 글자 검색(가중치 0.5) → 후보 30개를 `rerank-3-lite`로 재정렬 | 뜻 검색 + 키워드 + 개체 연결, 최소 점수 0 | recall 예산 `high`, 사실 32,768토큰 + 원문 조각 16,384토큰까지, 재정렬 `hs-rerank-1` (맥에서 직접) |
| 그 밖 | 드림은 넣기 다음에 대화마다 한 번 (`bench/scripts/folio_dream_all.py`) | 사용자 지시문 끔 (원 도구 예시 설정과 같음), 원격 통계 끔 | 넣기를 동기로 (추출이 끝난 뒤 찾기) |

### 실제 질문: 내 기억에서 찾기

실제로 쓰는 질문 27개로 예전 기억 서버(mem0)와 비교했다. 자세한 측정은 [`memory/docs/PERFORMANCE.md`](memory/docs/PERFORMANCE.md)에 있다.

| | 정답이 1위 | 정답이 10위 안 | 응답 시간 (중앙값) |
|---|---:|---:|---:|
| **Folio** | **74.1%** | **88.9%** | **432ms** |
| mem0 | 63.0% | 70.4% | 497ms |

---

Made by [KMGeon](https://github.com/KMGeon)

## 라이선스

[Apache License 2.0](LICENSE). 함께 쓰는 글꼴의 라이선스는 [`NOTICE`](NOTICE)에 있습니다.
