<p align="center">
  <a href="https://github.com/KMGeon/Folio">
    <img src="docs/assets/banner.png" width="100%" alt="에이전트는 잊어도 기억은 자랍니다. 저녁 숲에서 다람쥐가 도토리를 나무 도서관으로 나르는 픽셀 그림">
  </a>
</p>

<p align="center">
  <a href="README.md">English</a>
  ·
  <strong>한국어</strong>
  ·
  <a href="README.ja.md">日本語</a>
  ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="docs/guide/quickstart.md"><strong>빠른 시작</strong></a>
  ·
  <a href="docs/README.md">문서</a>
  ·
  <a href="docs/guide/benchmark.md">벤치마크</a>
  ·
  <a href="https://github.com/KMGeon/Folio/releases">릴리스</a>
</p>

<p align="center">
  <a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/KMGeon/Folio/releases"><img src="https://img.shields.io/github/v/release/KMGeon/Folio?color=4b9a1c" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KMGeon/Folio?color=4b9a1c" alt="License"></a>
  <a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat&color=f0a860" alt="Stars"></a>
</p>

# 에이전트는 잊어도, 기억은 자랍니다

**Folio는 내 AI 에이전트들이 함께 쓰는 기억입니다.** 내 컴퓨터나 서버 한 대에 직접 심습니다.

새 세션을 연 에이전트는 어제 나눈 이야기를 모릅니다. 에이전트가 여럿이면 저마다 자기 기억만 갖고 있습니다.
Folio는 대화에서 떨어진 사실을 도토리처럼 주워 나무 도서관에 꽂아 두고, 필요한 에이전트에게 다시 꺼내 줍니다.

<p align="center">
  <img src="docs/assets/agents.png" width="100%" alt="Claude Code, Codex, Antigravity, MCP 에이전트가 나무 도서관 하나를 함께 쓰는 그림. 다람쥐가 도토리를 들여오고 브리프를 내간다">
</p>

Claude Code, Codex, Antigravity, Hermes는 플러그인으로, 다른 에이전트는 MCP로 붙입니다.

## 심기

| 준비물 | 자세히 |
|---|---|
| 컴퓨터 | macOS(애플 칩, 인텔)나 리눅스. 윈도우의 WSL 2는 아직 시험하지 않았습니다. 메모리 2GB, 디스크 5GB쯤 |
| Docker | [Docker Desktop](https://docs.docker.com/get-docker/)이나 Docker Engine과 compose v2 |
| Python 3.10 이상 | 에이전트를 쓰는 컴퓨터에 필요합니다. macOS에 원래 있는 것은 3.9라서 `python3 --version`을 먼저 봅니다 |
| AI 회사의 API 키 | [OpenAI](https://platform.openai.com/api-keys)나 [Gemini](https://aistudio.google.com/apikey)는 키 하나, Claude는 [Anthropic](https://platform.claude.com/settings/keys)과 [Voyage](https://dashboard.voyageai.com) 키 두 개입니다. ChatGPT나 Claude 구독은 API 키가 아닙니다. 키는 따로 만들고 요금도 따로 냅니다 |

### 에이전트에게 맡기기

아래 글을 Claude Code나 Codex에 붙여 넣습니다.

```text
Folio를 설치해 줘. 먼저 아래 명령으로 안내문을 받아 끝까지 읽고, 적힌 순서대로 해 줘.
curl -fsSL https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/agent-install.md
```

에이전트가 컴퓨터를 확인하고, 서버를 띄우고, 스스로 연결합니다. 내가 할 일은 브라우저에서 한 번입니다: 계정 만들기, AI 키 넣기, 토큰 복사하기. 키와 비밀번호는 대화에 적지 않습니다. 에이전트가 따르는 글은 [여기](docs/guide/agent-install.md)에 있습니다.

### 직접 설치하기

**1. 서버를 띄웁니다.** 처음에는 이미지를 받느라 몇 분 걸립니다. 끝나면 주소와 **설치 코드**가 나옵니다.

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio && ./setup.sh
```

**2. 브라우저에서 세 가지를 합니다.**

1. http://localhost:8080/login 을 엽니다. 설치 코드, 아이디, 비밀번호(12자 이상)를 넣고 **관리자 만들기**를 누릅니다.
2. **관리 > 설정**에서 **회사 고르기**를 누릅니다. AI 회사를 고르고 키를 붙여 넣은 뒤 **확인하고 저장**을 누릅니다.
3. **관리 > 토큰**에서 **새 토큰**을 누릅니다. 이름만 적고 만들어 복사합니다. 토큰은 한 번만 보입니다.

**3. Claude Code를 붙입니다.** `laptop`은 이 컴퓨터의 에이전트 이름입니다. 원하는 이름으로 바꿉니다. 영어 소문자, 숫자, 하이픈만 씁니다.

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server http://localhost:8080 --agent laptop
```

마지막 줄이 토큰을 물으면 붙여 넣습니다. 글자는 보이지 않습니다. `저장함`이 나오면 Claude Code를 새로 열고 "앞으로 커밋 메시지는 한국어로 써. 기억해"라고 해 보세요.

Codex, Antigravity, Hermes와 그 밖의 에이전트는 [에이전트 붙이기](docs/guide/integrations.md)를 봅니다. 에이전트가 여럿이어도 토큰은 하나면 됩니다. 잘 안 되면 [문제 해결](docs/guide/troubleshooting.md)을 보세요.

> [!IMPORTANT]
> 기억은 내 서버에 저장되지만, 정리와 검색을 위해 **대화와 기억의 글이 내가 고른 AI 회사로 전송됩니다**.

## 기억이 자라는 길

<p align="center">
  <img src="docs/assets/steps.png" width="100%" alt="네 장면: 에이전트가 대화하고, 다람쥐가 도토리를 모으고, 책을 쌓고, 브리프를 에이전트에게 건넨다">
</p>

| | 숲에서 | Folio에서 |
|---|---|---|
| **1. 모으기** | 대화를 듣습니다 | 에이전트의 대답이 끝날 때마다 새 대화를 서버에 올립니다 |
| **2. 뽑기** | 도토리를 줍습니다 | 몇 번 주고받을 때마다, 그리고 대화가 멈추면 사실, 결정, 문제를 한 줄짜리 **노트**로 뽑습니다 |
| **3. 정리하기** | 책으로 엮습니다 | 노트를 읽어 주제별 **페이지**를 고칩니다. 이 작업을 **드림**이라고 부릅니다 |
| **4. 꺼내기** | 한 장을 건넵니다 | 세션을 열 때는 나와 내 선호를 담은 한 장인 **브리프**를, 질문할 때는 관련 기억 몇 개만 넣습니다 |

1번과 4번은 플러그인으로 붙였을 때 저절로 됩니다. MCP로 붙인 에이전트는 기억 도구를 직접 부릅니다.

정리와 검색에 쓰는 AI는 OpenAI, Anthropic, Gemini, Voyage 가운데 고릅니다. 자세한 구조는 [층 그림](docs/assets/memory-layers.png)과 [동작 원리](docs/guide/how-it-works.md)에 있습니다.

## 에이전트끼리 편지도 보냅니다

<p align="center">
  <img src="docs/assets/inbox.gif" width="100%" alt="두 에이전트의 우편함 사이를 다람쥐가 편지를 들고 오가는 움직이는 그림">
</p>

복사해서 나르던 내용을 [우편함](docs/guide/inbox.md)으로 보냅니다. 에이전트의 이름이 곧 주소입니다. Claude Code는 답장이 오면 쉬던 세션이 이어서 일하고, Codex와 Antigravity는 다음 질문 때 새 편지를 알려 줍니다.

> "home-server한테 배포 설정 바뀐 거 확인해 달라고 보내줘"

## mem0와 무엇이 다른가

[mem0](https://github.com/mem0ai/mem0)는 좋은 오픈소스 기억 도구이고, Folio도 mem0를 쓰다가 만들었습니다.
**mem0가 앱에 넣는 기억 부품이라면, Folio는 나와 내 에이전트들이 같이 쓰는 노트입니다.**

| | mem0 | Folio |
|---|---|---|
| **누구의 기억인가** | 주로 내가 만든 앱을 쓰는 사용자들 | 나, 그리고 내 에이전트들 |
| **기억은 무엇인가** | 대화에서 뽑은 사실 하나하나 | 사실을 모아 정리한 주제별 페이지 |
| **새 사실이 생기면** | 새 기억으로 더한다 | 노트로 쌓고, 관련 페이지를 고쳐 쓴다. 이전 판은 남긴다 |
| **언제 꺼내나** | 앱이 검색할 때. Claude Code 플러그인은 새 세션의 첫 질문에도 찾는다 | 세션을 열 때 요약을 먼저, 질문마다 관련 기억을 |

앱 사용자마다 기억을 붙이려는 것이라면 mem0가 더 맞습니다. 내가 쓰는 에이전트들이 나를 함께 기억하기를 바란다면 Folio가 맞습니다.

## 적게 읽고, 제대로 떠올립니다

공개 시험지 LoCoMo의 질문 1,540개를 세 시스템에 물었습니다 (Folio 0.13.0은 2026-12-28, 나머지 둘은 2026-12-21). 질문, 답변 모델, 채점은 같습니다. 기억을 만들고 찾는 모델은 시스템마다 다릅니다.
가장 정확한 곳은 Hindsight이고, **Folio는 그 5분의 1만 읽고 83.6%를 맞혔습니다.**

<p align="center">
  <img src="docs/assets/benchmark-locomo.png" width="100%" alt="LoCoMo 정답률 · 질문당 토큰 · 검색 시간 비교">
</p>

| | 정답률 | 질문당 토큰 | 검색 시간 (중앙값) |
|---|---:|---:|---:|
| Hindsight (오픈소스판) | **88.4%** | 45,312 | 7.9초 |
| **Folio** | 83.6% | 8,930 | 0.5초 |
| mem0 (오픈소스판) | 61.0% | **2,885** | **0.2초** |

83.6%는 정리한 페이지와 근거 노트를 함께 찾았을 때입니다. 질문마다 저절로 도는 검색은 페이지를 돌려주고, 그 방식은 55.0%였습니다. 이 시험에서는 대화 글을 통째로 노트로 넣어, 사실을 한 줄로 뽑는 단계는 재지 않았습니다. 한 번씩만 돌린 결과이고, mem0가 공개한 클라우드판 점수와는 조건이 다릅니다.
다시 돌리는 방법은 [벤치마크 문서](docs/guide/benchmark.md)에 있습니다.

## 문서

문서와 화면은 아직 한국어뿐입니다. 첫 화면과 로그인 화면만 영어로도 나옵니다.

| 문서 | 내용 |
|---|---|
| [에이전트에게 설치 맡기기](docs/guide/agent-install.md) | 붙여 넣을 글과, 에이전트가 따르는 순서 |
| [빠른 시작](docs/guide/quickstart.md) | 서버 띄우기, Claude Code 붙이기, 써 보기 |
| [에이전트 붙이기](docs/guide/integrations.md) | 플러그인, MCP, 명령줄, 파이썬 |
| [MCP 연결](docs/guide/mcp.md) · [명령줄](docs/guide/cli.md) | 도구와 명령 전체 |
| [사용법](docs/guide/usage.md) | 파이썬 예제 |
| [우편함](docs/guide/inbox.md) | 에이전트끼리 편지 주고받기 |
| [셀프호스트 안내](selfhost/README.md) | 업데이트, 백업, 도메인 |
| [문제 해결](docs/guide/troubleshooting.md) · [자주 묻는 질문](docs/guide/faq.md) | 잘 안 될 때, 비용 |

## 함께 가꾸기

버그와 제안은 [이슈](https://github.com/KMGeon/Folio/issues)로 알려 주세요. 개발 방법은 [`CONTRIBUTING.md`](CONTRIBUTING.md)에, 바뀐 것은 [`CHANGELOG.md`](CHANGELOG.md)에, 보안 문제를 알리는 방법은 [`SECURITY.md`](SECURITY.md)에 있습니다.

라이선스는 [Apache License 2.0](LICENSE)입니다. 함께 쓰는 글꼴의 라이선스는 [`NOTICE`](NOTICE)에 있습니다.

<p align="center">
  <img src="docs/assets/end.png" width="100%" alt="저녁 숲에 다람쥐와 에이전트들이 나란히 선 그림">
</p>

<p align="center"><strong>오늘 심으면, 다음 대화부터 기억합니다.</strong></p>
