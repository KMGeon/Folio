<div align="center">

<img src="docs/assets/banner.png" alt="Folio Memory — AI 에이전트를 위한 셀프호스트 기억 서버" width="720">

<h3>에이전트는 잊어도, 폴리오는 기억한다.</h3>

<p>Claude Code · Antigravity 같은 AI 에이전트의 대화를 모아 두고, 다음 대화에 필요한 기억을 꺼내 준다.<br>
아무것도 지우지 않고 버전으로 남긴다. 내 서버 한 대에서 돈다.</p>

<p>
<a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
<a href="https://github.com/KMGeon/Folio/commits/main"><img src="https://img.shields.io/github/last-commit/KMGeon/Folio?color=8c4fff" alt="마지막 커밋"></a>
<a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat&color=ed7100" alt="Stars"></a>
<img src="https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white" alt="Python 3.12">
<img src="https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white" alt="Next.js 16">
<img src="https://img.shields.io/badge/PostgreSQL-17%20·%20pgvector-3b48cc?logo=postgresql&logoColor=white" alt="PostgreSQL 17">
</p>

<p>
<a href="#빠른-시작">빠른 시작</a> ·
<a href="#아키텍처">아키텍처</a> ·
<a href="#성능">성능</a> ·
<a href="#문서">문서</a> ·
<a href="SECURITY.md">보안</a>
</p>

</div>

---

## 무엇을 하나

| | 기능 | 설명 |
|---|---|---|
| 🧠 | **기억** | 세션 시작에 나에 대한 정리(USER·MEMORY)를, 질문마다 관련 기억을 에이전트에 넣어 준다 |
| 🔎 | **검색** | 뜻 검색(pgvector) + 글자 검색(pg_bigm)을 섞고 다시 순위를 매긴다 |
| 🌙 | **드림** | 쌓인 대화를 주기적으로 읽어 주제별 기억으로 정리한다. 원문은 덧붙이기만 하고 지우지 않는다 |
| 📮 | **우편함** | 에이전트끼리 편지를 주고받는다. 새 편지가 오면 쉬고 있던 Claude Code 세션을 깨운다 |
| ⏰ | **예약 작업 · 서재** | 정해진 시간에 에이전트 작업을 돌리고, 결과 문서를 서재에 모은다 |
| 🔐 | **셀프호스트** | 내 서버 한 대, Google 로그인, 비밀값은 1Password. 데이터가 밖으로 나가지 않는다 |

## 빠른 시작

### 1. 에이전트에 붙이기 (Claude Code)

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
folio-memory login --server https://<내-도메인>   # 웹에서 만든 토큰을 넣는다
folio-memory status                              # 기억 · 우편함 둘 다 확인
```

Antigravity 플러그인과 설정 칸은 [`plugins/README.md`](plugins/README.md)에 있다.

### 2. 개발

```bash
make setup      # server · memory · web 설치 + git 훅
make check      # 공개 검사 · lint · 타입 · 시험 (커밋 전)
make api-types  # server · memory OpenAPI → web 타입
```

### 3. 배포

`main`에 병합하면 GitHub Actions가 바뀐 폴더만 시험·빌드하고, 승인 뒤 서버에 blue/green으로 바꿔 끼운다.
서버 준비와 직접 배포 방법은 [`deploy/README.md`](deploy/README.md).

## 아키텍처

<p align="center">
<img src="docs/assets/architecture.png" alt="Folio 아키텍처" width="100%">
</p>

> 원본: [`docs/assets/architecture.drawio`](docs/assets/architecture.drawio) — draw.io에서 열어 고친 뒤
> `drawio -x -f png -s 2 -b 20 -o docs/assets/architecture.png docs/assets/architecture.drawio`로 다시 내보낸다.

| 폴더 | 하는 일 | 시작점 |
|---|---|---|
| [`server/`](server) | 바깥 문. Google 로그인, 토큰, 우편함, 예약 작업, 서재, MCP, memory 게이트웨이 | `server/AGENTS.md` |
| [`memory/`](memory) | 기억 서버와 작업자(드림 · 임베딩), 파이썬 SDK(`memory/sdk`) | `memory/AGENTS.md` |
| [`web/`](web) | 화면 (Next.js) | `web/AGENTS.md` |
| [`plugins/`](plugins) | Claude Code · Antigravity 플러그인 (기억 + 우편함) | `plugins/README.md` |
| [`deploy/`](deploy) | 배포 컨트롤러, compose, DB 준비, 백업 | `deploy/README.md` |

세 서비스는 따로 빌드·배포되고 HTTP로만 대화한다. PostgreSQL은 한 대지만 서비스마다 스키마와 DB 계정을 나눠 서로의 데이터에 손댈 수 없다.

### 기억 계층

<p align="center">
<img src="docs/assets/memory-layers.png" alt="Folio 기억 계층" width="100%">
</p>

> 원본: [`docs/assets/memory-layers.drawio`](docs/assets/memory-layers.drawio)

| 층 | 무엇 | 언제 만들어지나 |
|---|---|---|
| 0층 원문 줄 | 대화 기록 그대로 | Stop 훅이 새 줄만 올릴 때 |
| 1층 에피소드 | 사실 · 결정 · 문제 한 줄씩 | 줄이 멈추고 30분 뒤 Haiku가 뽑음 |
| 2층 페이지 | 주제별 기억 (버전으로 남음) | 그 뒤 5분, 드림(Sonnet)이 정리 |
| 3층 브리프 | USER · MEMORY 한 장 요약 | 드림이 낸 카드를 사람이 승인할 때 |

## 성능

실제 질문 27개로 예전 기억 서버(mem0)와 비교했다. 자세한 측정은 [`memory/docs/PERFORMANCE.md`](memory/docs/PERFORMANCE.md).

| | 정답이 1위 | 정답이 10위 안 | 응답 시간 (중앙값) |
|---|---:|---:|---:|
| **Folio** | **74.1%** | **88.9%** | **432ms** |
| mem0 | 63.0% | 70.4% | 497ms |

## 문서

| 문서 | 내용 |
|---|---|
| [`docs/DESIGN.md`](docs/DESIGN.md) | 전체 설계 |
| [`docs/CONTRACTS.md`](docs/CONTRACTS.md) | 폴더 사이 약속 (경로 · 머리글 · 스키마) |
| [`memory/docs/ARCHITECTURE.md`](memory/docs/ARCHITECTURE.md) | 기억 서버 내부 구조 |
| [`memory/docs/dream-rules.md`](memory/docs/dream-rules.md) | 드림이 기억을 정리하는 규칙 |

## 보안

비밀값은 저장소에 두지 않는다. 운영 값은 1Password 참조(`env/prod/*.env.op`)만 있고 배포할 때 채워진다.
커밋 훅과 CI가 IP · 이메일 · 비밀값 모양을 막는다. 취약점은 공개 이슈 대신 **Security → Report a vulnerability**로 알려 주세요. 자세한 정책은 [`SECURITY.md`](SECURITY.md).

<div align="center">
<sub>Made by <a href="https://github.com/KMGeon">KMGeon</a></sub>
</div>
