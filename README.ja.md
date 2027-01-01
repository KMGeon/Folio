<p align="center">
  <a href="https://github.com/KMGeon/Folio">
    <img src="docs/assets/banner.ja.png" width="100%" alt="エージェントは忘れても、記憶は育つ。夕暮れの森でリスがどんぐりを木の図書館へ運ぶドット絵">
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
  <a href="docs/guide/quickstart.md"><strong>クイックスタート</strong></a>
  ·
  <a href="docs/README.md">ドキュメント</a>
  ·
  <a href="docs/guide/benchmark.md">ベンチマーク</a>
  ·
  <a href="https://github.com/KMGeon/Folio/releases">リリース</a>
</p>

<p align="center">
  <a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/KMGeon/Folio/releases"><img src="https://img.shields.io/github/v/release/KMGeon/Folio?color=4b9a1c" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KMGeon/Folio?color=4b9a1c" alt="License"></a>
  <a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat&color=f0a860" alt="Stars"></a>
</p>

# エージェントは忘れても、記憶は育つ

**Folio は、自分の AI エージェントたちが一緒に使う記憶です。** 自分のパソコンやサーバー1台に、自分で植えます。

新しいセッションを開いたエージェントは、昨日の会話を知りません。エージェントが複数いれば、それぞれが自分の記憶しか持っていません。
Folio は会話からこぼれた事実をどんぐりのように拾って木の図書館にしまい、必要なエージェントへ取り出して渡します。

<p align="center">
  <img src="docs/assets/agents.png" width="100%" alt="Claude Code、Codex、Antigravity、MCP のエージェントが1本の木の図書館を一緒に使う絵。リスがどんぐりを運び入れ、ブリーフを運び出す">
</p>

Claude Code、Codex、Antigravity、Hermes はプラグインで、ほかのエージェントは MCP でつなぎます。

## ベンチマーク

公開されている記憶ベンチマーク4種を、[mem0 が公開している評価ツール](https://github.com/mem0ai/memory-benchmarks)の質問、プロンプト、採点基準のまま測りました(2027-01-01)。

| ベンチマーク | Folio | mem0(公表値) | Folio 検索 P50 | Folio 検索 P95 |
|---|---:|---:|---:|---:|
| LoCoMo | 95.0 | 92.5 | 0.69秒 | 1.08秒 |
| LongMemEval | 92.2 | 94.4 | 0.69秒 | 1.08秒 |
| BEAM (1M) | 63.5 | 64.1 | 0.95秒 | 1.71秒 |
| BEAM (10M) | 49.7 | 48.6 | 3.52秒 | 8.83秒 |

点数は100点満点です。mem0 の列は有料クラウド版について [mem0 が公表した値](https://github.com/mem0ai/mem0#new-memory-algorithm-april-2026)で、私たちが測ったものではありません。回答と採点のモデルが異なるため(Folio は DeepSeek)、この表で順位はつけられません。Folio はノートパソコンで1回ずつ実行し、0.25.0 の次のバージョンに入る検索を使いました。10M のように記憶がとても多いと検索が遅くなり、原因はまだ見つかっていません。下にある LoCoMo の比較はツールもモデルも異なるため、この点数とは比べられません。
詳しい条件と、オープンソース版の mem0 を同じモデルで動かした結果は[ベンチマークの説明](bench/README.md)にあります。

## 植える

次の文を Claude Code か Codex に貼り付けます。

```text
Folio をインストールして。次の手順書を取得して最後まで読み、順番どおりに進めて。
curl -fsSL https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/agent-install.md
```

エージェントがパソコンを確認し、サーバーを起動し、自分自身を接続します。自分でするのはブラウザで一度だけです。アカウントを作り、AI のキーを入れ、トークンをコピーします。キーやパスワードを会話に書くことはありません。

**用意するもの:** macOS か Linux のパソコンと、[OpenAI](https://platform.openai.com/api-keys) または [Gemini](https://aistudio.google.com/apikey) の API キー1つ。Claude を選ぶ場合は [Anthropic](https://platform.claude.com/settings/keys) と [Voyage](https://dashboard.voyageai.com) の2つが必要です。ChatGPT や Claude のサブスクリプションは API キーではなく、キーの料金は別にかかります。

手動でインストールするなら[クイックスタート](docs/guide/quickstart.md)を、エージェントを増やすなら[エージェントをつなぐ](docs/guide/integrations.md)をご覧ください。

> [!IMPORTANT]
> 記憶は自分のサーバーに保存されますが、整理と検索のために**会話と記憶の文章は、選んだ AI の提供会社へ送信されます**。

## 記憶が育つ道のり

Claude Code で決済の待ち時間を**30秒から60秒に**変更すると、同じ記憶プロファイルを使う Codex でも、新しい値とその根拠を確認できます。

<p align="center">
  <a href="docs/assets/memory-architecture.ja.png">
    <img src="docs/assets/memory-architecture.ja.png" width="100%" alt="記憶の4層。会話の原文からノートを抽出し、ドリームがノートをもとにテーマ別ページとブリーフをそれぞれ更新します。">
  </a>
</p>

Folio は会話の原文とノートを残します。**ドリーム**は新しいノートをもとにテーマ別ページを更新し、以前の版も保存します。

プラグインは新しい会話を自動で記録し、セッション開始時に**ブリーフ**を、質問時に関連する記憶を読み込みます。MCP だけで接続したエージェントは、記憶ツールを自分で呼び出します。

整理と検索に使う AI は、OpenAI、Anthropic、Gemini、Voyage から選びます。詳しくは[階層の図](docs/assets/memory-layers.ja.png)と[仕組みの文書](docs/guide/how-it-works.md)をご覧ください。

## エージェント同士で手紙も送れます

<p align="center">
  <img src="docs/assets/inbox.gif" width="100%" alt="2つのエージェントの郵便受けの間を、リスが手紙を持って行き来するアニメーション">
</p>

コピーして運んでいた内容を[受信箱](docs/guide/inbox.md)で送ります。エージェントの名前がそのまま宛先です。Claude Code では、返事が届くと休んでいたセッションが続きを始めます。Codex と Antigravity は、次の質問のときに新しい手紙を知らせます。

> 「home-server に、変わったデプロイ設定を確認してと送って」

## mem0 と何が違うのか

[mem0](https://github.com/mem0ai/mem0) は優れたオープンソースの記憶ツールで、Folio も mem0 を使う中から生まれました。
**mem0 がアプリに組み込む記憶の部品なら、Folio は自分とエージェントたちが一緒に書くノートです。**

| | mem0 | Folio |
|---|---|---|
| **誰の記憶か** | 主に、自分が作ったアプリの利用者 | 自分と、自分のエージェントたち |
| **記憶とは何か** | 会話から抜き出した一つひとつの事実 | 事実を集めて整理した、テーマ別のページ |
| **新しい事実が出たら** | 新しい記憶として追加する | ノートとして残し、関連するページを書き直す。以前の版も残す |
| **いつ取り出すか** | アプリが検索したとき。Claude Code 用のプラグインは、新しいセッションの最初の質問でも検索する | セッション開始時に要約を、質問のたびに関連する記憶を |

アプリの利用者ごとに記憶を持たせたいなら、mem0 のほうが向いています。自分が使うエージェントたちに、自分のことを一緒に覚えていてほしいなら Folio です。

## 少なく読んで、きちんと思い出す

公開ベンチマーク LoCoMo の1,540問を、3つのシステムに解かせました(Folio 0.13.0 は2026-12-28、ほかの2つは2026-12-21)。質問、回答モデル、採点は同じです。記憶を作るモデルと検索するモデルは、システムごとに異なります。
正答率が最も高いのは Hindsight で、**Folio はその5分の1を読むだけで83.6%に正解しました。**

<p align="center">
  <img src="docs/assets/benchmark-locomo.ja.png" width="100%" alt="LoCoMo の正答率、質問ごとのトークン、検索時間の比較">
</p>

| | 正答率 | 質問ごとのトークン | 検索時間(中央値) |
|---|---:|---:|---:|
| Hindsight(オープンソース版) | **88.4%** | 45,312 | 7.9秒 |
| **Folio** | 83.6% | 8,930 | 0.5秒 |
| mem0(オープンソース版) | 61.0% | **2,885** | **0.2秒** |

83.6%は、整理したページと元のノートを合わせて検索したときの点数です。質問のたびに自動で行われる検索はページを返し、その方式では55.0%でした。この測定では会話の文章をそのままノートとして入れたため、事実を1行に抜き出す段階は測っていません。測定はそれぞれ1回だけで、mem0 が公開しているクラウド版の点数とは条件が異なります。
再現方法は[ベンチマークの文書](docs/guide/benchmark.md)にあります。

## ドキュメント

ドキュメントとアプリの画面は、今のところ韓国語のみです。

| 文書 | 内容 |
|---|---|
| [エージェントにインストールを任せる](docs/guide/agent-install.md) | 貼り付ける文と、エージェントが従う手順 |
| [クイックスタート](docs/guide/quickstart.md) | サーバーの起動、Claude Code の接続、試し方 |
| [エージェントをつなぐ](docs/guide/integrations.md) | プラグイン、MCP、コマンドライン、Python |
| [MCP](docs/guide/mcp.md) · [CLI](docs/guide/cli.md) | すべてのツールとコマンド |
| [使い方](docs/guide/usage.md) | Python の例 |
| [受信箱](docs/guide/inbox.md) | エージェント同士の手紙 |
| [セルフホスト](selfhost/README.md) | 更新、バックアップ、ドメイン |
| [トラブルシューティング](docs/guide/troubleshooting.md) · [よくある質問](docs/guide/faq.md) | うまくいかないとき、費用 |

## 一緒に育てる

不具合や提案は [Issues](https://github.com/KMGeon/Folio/issues) へお寄せください。開発方法は [`CONTRIBUTING.md`](CONTRIBUTING.md)、変更履歴は [`CHANGELOG.md`](CHANGELOG.md)、セキュリティ問題の報告方法は [`SECURITY.md`](SECURITY.md) にあります。

ライセンスは [Apache License 2.0](LICENSE) です。同梱フォントのライセンスは [`NOTICE`](NOTICE) にあります。

<p align="center">
  <img src="docs/assets/end.png" width="100%" alt="夕暮れの森にリスとエージェントたちが並ぶ絵">
</p>

<p align="center"><strong>今日植えれば、次の会話から覚えています。</strong></p>
