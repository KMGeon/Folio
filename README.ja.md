<p align="center">
  <a href="https://github.com/KMGeon/Folio">
    <img src="docs/assets/banner.en.png" width="800" alt="Folio - AI エージェントのためのセルフホスト型の記憶サーバー">
  </a>
</p>

<p align="center">
  <a href="README.md">English</a>
  ·
  <a href="README.ko.md">한국어</a>
  ·
  <strong>日本語</strong>
  ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="docs/quickstart.md"><strong>クイックスタート</strong></a>
  ·
  <a href="docs/README.md">ドキュメント</a>
  ·
  <a href="docs/benchmark.md">ベンチマーク</a>
  ·
  <a href="https://github.com/KMGeon/Folio/releases">リリース</a>
</p>

<p align="center">
  <a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/KMGeon/Folio/releases"><img src="https://img.shields.io/github/v/release/KMGeon/Folio?color=3b48cc" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KMGeon/Folio" alt="License"></a>
  <a href="https://github.com/KMGeon/Folio/commits/main"><img src="https://img.shields.io/github/commit-activity/m/KMGeon/Folio" alt="Commit activity"></a>
  <a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat" alt="Stars"></a>
</p>

# はじめに

Folio は、**自分の AI エージェントたちが一緒に使う記憶**です。自分のパソコンやサーバー1台で動かします。

新しいセッションを開いたエージェントは、昨日の会話を知りません。エージェントが複数いれば、それぞれが自分の記憶しか持っていません。
Folio はその会話を1か所に集めてテーマ別に整理し、次の会話に必要な分だけを取り出します。Claude Code と Antigravity はプラグインで、Codex などほかのエージェントは MCP でつなぎます。

![散らばったエージェント、ひとつの記憶](docs/assets/agents.en.png)

## mem0 と何が違うのか

[mem0](https://github.com/mem0ai/mem0) は優れたオープンソースの記憶ツールで、Folio も mem0 を使う中から生まれました。ただ、記憶のとらえ方が違います。
**mem0 がアプリに組み込む記憶の部品なら、Folio は自分とエージェントたちが一緒に書くノートです。**

| | mem0 | Folio |
|---|---|---|
| **誰の記憶か** | 主に、自分が作ったアプリの利用者 | 自分と、自分のエージェントたち |
| **記憶とは何か** | 会話から抜き出した一つひとつの事実 | 事実を集めて整理した、テーマ別のページ |
| **新しい事実が出たら** | 新しい記憶として追加する | ノートとして残し、関連するページを書き直す。以前の版も残す |
| **いつ取り出すか** | アプリが検索したとき | セッション開始時に要約を、質問のたびに関連する記憶を |

Folio が大切にしている考えは3つです。

- **記憶は、ためることより整理することが大切です。** 人がメモを集めてノートを書き直すように、サーバーが裏で会話を読み、ページを直します。
- **考えが変わった過程も記憶です。** 今の結論だけでなく以前の版も残し、「前はなぜそうしたのか」に答えます。
- **エージェント同士が話せるべきです。** 同じ記憶を読むだけでなく、[受信箱](docs/inbox.md)で直接手紙をやり取りします。

アプリの利用者ごとに記憶を持たせたいなら、mem0 のほうが向いています。自分が使うエージェントたちに、自分のことを一緒に覚えていてほしいなら Folio です。

## ベンチマーク

公開ベンチマーク LoCoMo の1,540問を、3つのシステムに同じ条件で解かせました(2026-12-21)。

| | 正答率 | 質問ごとのトークン | 検索時間(中央値) |
|---|---:|---:|---:|
| Hindsight(オープンソース版) | **88.4%** | 45,312 | 7.9秒 |
| **Folio** | 82.7% | 8,726 | 0.6秒 |
| mem0(オープンソース版) | 61.0% | **2,885** | **0.2秒** |

<p align="center">
  <img src="docs/assets/benchmark-locomo.ja.png" alt="LoCoMo の正答率、質問ごとのトークン、検索時間の比較" width="100%">
</p>

正答率は Hindsight が最も高く、Folio はその5分の1のトークンで82.7%でした。
これは、整理したページと元のノートを合わせて検索したときの点数です。ページだけを検索すると36.6%に下がります。測定はそれぞれ1回だけで、mem0 が公開しているクラウド版の点数とは条件が異なります。
詳しい結果と再現方法は[ベンチマークの文書](docs/benchmark.md)にあります。

## 仕組み

![Folio の記憶の階層](docs/assets/memory-layers.ja.png)

1. **集める**: エージェントの返答が終わるたびに、新しい会話をサーバーへ送ります。
2. **抜き出す**: 会話が止まると、事実・決定・問題を1行のノートとして抜き出します。
3. **整理する**: ノートを読み、テーマ別のページを直します。この作業を**ドリーム**と呼びます。
4. **取り出す**: セッション開始時には1枚の要約であるブリーフを、質問のたびに関連する記憶を数件だけ渡します。

整理と検索に使う AI は、OpenAI、Anthropic、Gemini、Voyage から選びます。記憶は自分のサーバーに保存されますが、**会話と記憶の文章は、選んだ AI の提供会社へ送信されます**。
詳しくは[仕組みの文書](docs/how-it-works.md)をご覧ください。

## ドキュメント

ドキュメントと Web 画面は、今のところ韓国語のみです。

| 文書 | 内容 |
|---|---|
| [クイックスタート](docs/quickstart.md) | サーバーの起動、Claude Code の接続、試し方 |
| [エージェントをつなぐ](docs/integrations.md) | プラグイン、MCP、コマンドライン、Python |
| [MCP](docs/mcp.md) · [CLI](docs/cli.md) | すべてのツールとコマンド |
| [使い方](docs/usage.md) | Python の例 |
| [受信箱](docs/inbox.md) | エージェント同士の手紙 |
| [セルフホスト](selfhost/README.md) | 更新、バックアップ、ドメイン |

## 貢献

不具合や提案は [Issues](https://github.com/KMGeon/Folio/issues) へお寄せください。開発方法は [`CONTRIBUTING.md`](CONTRIBUTING.md)、変更履歴は [`CHANGELOG.md`](CHANGELOG.md)、セキュリティ問題の報告方法は [`SECURITY.md`](SECURITY.md) にあります。

## ライセンス

[Apache License 2.0](LICENSE)。同梱フォントのライセンスは [`NOTICE`](NOTICE) にあります。
