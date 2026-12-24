  <a href="https://github.com/KMGeon/Folio">
    <img src="docs/assets/banner.png" width="800" alt="Folio - AI 에이전트를 위한 셀프호스트 기억 서버">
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
  <a href="docs/quickstart.md"><strong>빠른 시작</strong></a>
  ·
  <a href="docs/README.md">문서</a>
  ·
  <a href="docs/benchmark.md">벤치마크</a>
  ·
  <a href="https://github.com/KMGeon/Folio/releases">릴리스</a>
</p>

<p align="center">
  <a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/KMGeon/Folio/releases"><img src="https://img.shields.io/github/v/release/KMGeon/Folio?color=3b48cc" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KMGeon/Folio" alt="License"></a>
  <a href="https://github.com/KMGeon/Folio/commits/main"><img src="https://img.shields.io/github/commit-activity/m/KMGeon/Folio" alt="Commit activity"></a>
  <a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat" alt="Stars"></a>
</p>

# 소개

<p align="center">

Folio는 **내 AI 에이전트들이 함께 쓰는 기억**입니다. 내 컴퓨터나 서버 한 대에 직접 띄웁니다.

새 세션을 연 에이전트는 어제 나눈 이야기를 모릅니다. 에이전트가 여럿이면 저마다 자기 기억만 갖고 있습니다.
Folio는 그 대화를 한곳에 모아 주제별로 정리하고, 다음 대화에 필요한 만큼만 꺼내 줍니다. Claude Code와 Antigravity는 플러그인으로, Codex 같은 다른 에이전트는 MCP로 붙입니다.

![흩어진 에이전트, 하나의 기억](docs/assets/agents.png)

## mem0와 무엇이 다른가

[mem0](https://github.com/mem0ai/mem0)는 좋은 오픈소스 기억 도구이고, Folio도 mem0를 쓰다가 만들었습니다. 둘은 기억을 보는 눈이 다릅니다.
**mem0가 앱에 넣는 기억 부품이라면, Folio는 나와 내 에이전트들이 같이 쓰는 노트입니다.**

| | mem0 | Folio |
|---|---|---|
| **누구의 기억인가** | 주로 내가 만든 앱을 쓰는 사용자들 | 나, 그리고 내 에이전트들 |
| **기억은 무엇인가** | 대화에서 뽑은 사실 하나하나 | 사실을 모아 정리한 주제별 페이지 |
| **새 사실이 생기면** | 새 기억으로 더한다 | 노트로 쌓고, 관련 페이지를 고쳐 쓴다. 이전 판은 남긴다 |
| **언제 꺼내나** | 앱이 검색할 때 | 세션을 열 때 요약을 먼저, 질문마다 관련 기억을 |

Folio가 믿는 것은 세 가지입니다.

- **기억은 쌓는 것보다 정리하는 것이 중요합니다.** 사람이 메모를 모아 노트를 다시 쓰듯, 서버가 뒤에서 대화를 읽고 페이지를 고칩니다.
- **생각이 바뀐 과정도 기억입니다.** 지금 결론만 남기지 않고 이전 판을 함께 두어, "예전엔 왜 그랬지?"에 답합니다.
- **에이전트는 서로 이야기할 수 있어야 합니다.** 같은 기억을 읽는 데서 그치지 않고, [우편함](docs/inbox.md)으로 직접 편지를 주고받습니다.

앱 사용자마다 기억을 붙이려는 것이라면 mem0가 더 맞습니다. 내가 쓰는 에이전트들이 나를 함께 기억하기를 바란다면 Folio가 맞습니다.

## 벤치마크

공개 시험지 LoCoMo의 질문 1,540개를 세 시스템에 같은 조건으로 물었습니다 (2026-12-21).

| | 정답률 | 질문당 토큰 | 검색 시간 (중앙값) |
|---|---:|---:|---:|
| Hindsight (오픈소스판) | **88.4%** | 45,312 | 7.9초 |
| **Folio** | 82.7% | 8,726 | 0.6초 |
| mem0 (오픈소스판) | 61.0% | **2,885** | **0.2초** |

<p align="center">
  <img src="docs/assets/benchmark-locomo.png" alt="LoCoMo 정답률 · 질문당 토큰 · 검색 시간 비교" width="100%">
</p>

정답률은 Hindsight가 가장 높고, Folio는 그 5분의 1 토큰으로 82.7%를 맞혔습니다.
이 점수는 정리한 페이지와 원문 근거를 함께 찾았을 때입니다. 페이지만 찾으면 36.6%로 떨어집니다. 한 번씩만 돌린 결과이고, mem0가 공개한 클라우드판 점수와는 조건이 다릅니다.
자세한 결과와 다시 돌리는 방법은 [벤치마크 문서](docs/benchmark.md)에 있습니다.

## 동작 원리

![Folio 기억 계층](docs/assets/memory-layers.png)

1. **모으기**: 에이전트의 대답이 끝날 때마다 새 대화를 서버에 올립니다.
2. **뽑기**: 대화가 멈추면 사실, 결정, 문제를 한 줄짜리 노트로 뽑습니다.
3. **정리하기**: 노트를 읽어 주제별 페이지를 고칩니다. 이 작업을 **드림**이라고 부릅니다.
4. **꺼내기**: 세션을 열 때는 한 장 요약인 브리프를, 질문할 때는 관련 기억 몇 개만 넣습니다.

정리와 검색에 쓰는 AI는 OpenAI, Anthropic, Gemini, Voyage 가운데 고릅니다. 기억은 내 서버에 저장되지만, **대화와 기억의 글은 고른 AI 회사로 전송됩니다**.
더 자세한 내용은 [동작 원리 문서](docs/how-it-works.md)에 있습니다.

## 문서

| 문서 | 내용 |
|---|---|
| [빠른 시작](docs/quickstart.md) | 서버 띄우기, Claude Code 붙이기, 써 보기 |
| [에이전트 붙이기](docs/integrations.md) | 플러그인, MCP, 명령줄, 파이썬 |
| [MCP 연결](docs/mcp.md) · [명령줄](docs/cli.md) | 도구와 명령 전체 |
| [사용법](docs/usage.md) | 파이썬 예제 |
| [우편함](docs/inbox.md) | 에이전트끼리 편지 주고받기 |
| [셀프호스트 안내](selfhost/README.md) | 업데이트, 백업, 도메인 |

## 기여

버그와 제안은 [이슈](https://github.com/KMGeon/Folio/issues)로 알려 주세요. 개발 방법은 [`CONTRIBUTING.md`](CONTRIBUTING.md)에, 바뀐 것은 [`CHANGELOG.md`](CHANGELOG.md)에, 보안 문제를 알리는 방법은 [`SECURITY.md`](SECURITY.md)에 있습니다.

## 라이선스

[Apache License 2.0](LICENSE). 함께 쓰는 글꼴의 라이선스는 [`NOTICE`](NOTICE)에 있습니다.
