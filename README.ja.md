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

## 植える

| 必要なもの | 詳細 |
|---|---|
| パソコン | macOS(Apple シリコン、Intel)または Linux。Windows の WSL 2 はまだ試していません。メモリ約2GB、ディスク約5GB |
| Docker | [Docker Desktop](https://docs.docker.com/get-docker/)、または Docker Engine と Compose v2 |
| Python 3.10 以上 | エージェントを使うパソコンに必要です。macOS に最初から入っているのは 3.9 なので、先に `python3 --version` で確認します |
| AI の API キー | [OpenAI](https://platform.openai.com/api-keys) または [Gemini](https://aistudio.google.com/apikey) ならキー1つ、Claude なら [Anthropic](https://platform.claude.com/settings/keys) と [Voyage](https://dashboard.voyageai.com) の2つです。ChatGPT や Claude のサブスクリプションは API キーではありません。キーは別に作り、料金も別にかかります |

### エージェントに任せる

次の文を Claude Code か Codex に貼り付けます。

```text
Folio をインストールしてください。まず次のコマンドで手順書を取得して最後まで読み、書かれた順に進めてください。
curl -fsSL https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/agent-install.md
```

エージェントがパソコンを確認し、サーバーを起動し、自分自身を接続します。自分でするのはブラウザで一度だけです。アカウントを作り、AI のキーを入れ、トークンをコピーします。キーやパスワードを会話に書くことはありません。エージェントが読む手順書は[こちら](docs/guide/agent-install.md)です。

### 自分でインストールする

**1. サーバーを起動します。** 初回はイメージの取得に数分かかります。終わると、アドレスと**セットアップコード**が表示されます。

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio && ./setup.sh
```

**2. ブラウザで3つのことをします。** ログイン後の画面は韓国語なので、ボタン名は表示どおりに書いてあります。

1. http://localhost:8080/login を開きます。セットアップコード、ユーザー名、12文字以上のパスワードを入れて **Create admin** を押します。
2. **관리 > 설정**(管理 > 設定)で **회사 고르기**(提供会社を選ぶ)を押します。AI の提供会社を選び、キーを貼り付けて **확인하고 저장**(確認して保存)を押します。
3. **관리 > 토큰**(管理 > トークン)で **새 토큰**(新しいトークン)を押します。名前を入れて作成し、コピーします。トークンは一度しか表示されません。

**3. Claude Code をつなぎます。** `laptop` はこのパソコンのエージェント名です。好きな名前に変えてください。使えるのは英小文字、数字、ハイフンだけです。

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server http://localhost:8080 --agent laptop
```

最後のコマンドがトークンを尋ねるので、貼り付けます。文字は表示されません。`저장함`(保存しました)と出たら、Claude Code を新しく開いて「これからコミットメッセージは日本語で書いて。覚えておいて」と言ってみてください。

Codex、Antigravity、Hermes などは[エージェントをつなぐ](docs/guide/integrations.md)をご覧ください。エージェントが複数でも、トークンは1つで足ります。うまくいかないときは[トラブルシューティング](docs/guide/troubleshooting.md)をご覧ください。

> [!IMPORTANT]
> 記憶は自分のサーバーに保存されますが、整理と検索のために**会話と記憶の文章は、選んだ AI の提供会社へ送信されます**。

## 記憶が育つ道のり

<p align="center">
  <img src="docs/assets/steps.png" width="100%" alt="4つの場面: エージェントが会話し、リスがどんぐりを集め、本を積み、ブリーフをエージェントに渡す">
</p>

| | 森では | Folio では |
|---|---|---|
| **1. 集める** | 会話を聞く | エージェントの返答が終わるたびに、新しい会話をサーバーへ送ります |
| **2. 抜き出す** | どんぐりを拾う | 数往復ごとに、また会話が止まると、事実・決定・問題を1行の**ノート**として抜き出します |
| **3. 整理する** | 本に綴じる | ノートを読み、テーマ別の**ページ**を直します。この作業を**ドリーム**と呼びます |
| **4. 取り出す** | 1枚を手渡す | セッション開始時には自分と好みをまとめた1枚の**ブリーフ**を、質問のたびに関連する記憶を数件だけ渡します |

1と4は、プラグインでつないだときに自動で行われます。MCP でつないだエージェントは、記憶のツールを自分で呼び出します。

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
