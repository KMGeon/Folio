<p align="center">
  <a href="https://github.com/KMGeon/Folio">
    <img src="docs/assets/banner.en.png" width="100%" alt="代理会忘记，记忆会生长。黄昏的森林里，松鼠把橡果搬进树中图书馆的像素画">
  </a>
</p>

<p align="center">
  <a href="README.md">English</a>
  ·
  <a href="README.ko.md">한국어</a>
  ·
  <a href="README.ja.md">日本語</a>
  ·
  <strong>简体中文</strong>
</p>

<p align="center">
  <a href="docs/guide/quickstart.md"><strong>快速开始</strong></a>
  ·
  <a href="docs/README.md">文档</a>
  ·
  <a href="docs/guide/benchmark.md">基准测试</a>
  ·
  <a href="https://github.com/KMGeon/Folio/releases">版本发布</a>
</p>

<p align="center">
  <a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/KMGeon/Folio/releases"><img src="https://img.shields.io/github/v/release/KMGeon/Folio?color=4b9a1c" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KMGeon/Folio?color=4b9a1c" alt="License"></a>
  <a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat&color=f0a860" alt="Stars"></a>
</p>

# 代理会忘记，记忆会生长

**Folio 是你所有 AI 代理共用的一份记忆。** 由你亲手种在自己的电脑或一台服务器上。

代理每次打开新会话，都不知道昨天聊过什么。如果同时使用多个代理，它们各自只记得自己的对话。
Folio 像捡橡果一样拾起对话中掉落的事实，收进树中的图书馆，再取出来交给需要的代理。

<p align="center">
  <img src="docs/assets/agents.png" width="100%" alt="Claude Code、Codex、Antigravity 和 MCP 代理共用一座树中图书馆。一只松鼠搬进橡果，另一只送出简报">
</p>

Claude Code、Codex、Antigravity 和 Hermes 通过插件接入，其他代理通过 MCP 接入。

## 种下它

| 需要准备 | 说明 |
|---|---|
| 电脑 | macOS（Apple 芯片或 Intel）或 Linux。Windows 的 WSL 2 尚未测试。约 2GB 内存、5GB 磁盘 |
| Docker | [Docker Desktop](https://docs.docker.com/get-docker/)，或带 Compose v2 的 Docker Engine |
| Python 3.10 及以上 | 装在运行代理的电脑上。macOS 自带的是 3.9，请先用 `python3 --version` 查看 |
| AI 的 API 密钥 | [OpenAI](https://platform.openai.com/api-keys) 或 [Gemini](https://aistudio.google.com/apikey) 只需一个；Claude 需要 [Anthropic](https://platform.claude.com/settings/keys) 和 [Voyage](https://dashboard.voyageai.com) 两个。ChatGPT 或 Claude 的订阅不是 API 密钥，密钥要另外创建，费用也另外计算 |

### 让代理来安装

把下面这段文字粘贴到 Claude Code 或 Codex。

```text
请帮我安装 Folio。先用下面的命令获取安装说明，从头到尾读完，再按顺序执行。
curl -fsSL https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/agent-install.md
```

代理会检查电脑、启动服务器，并把自己接入。你只需在浏览器里操作一次：创建账号、填入 AI 密钥、复制令牌。密钥和密码不会写进对话。代理所遵循的说明在[这里](docs/guide/agent-install.md)。

### 自己动手安装

**1. 启动服务器。** 第一次要下载镜像，需要几分钟。完成后会显示地址和**安装码**。

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio && ./setup.sh
```

**2. 在浏览器里做三件事。** 登录后的界面是韩语，因此按钮名称按界面原样写出。

1. 打开 http://localhost:8080/login ，填写安装码、用户名和至少 12 个字符的密码，然后点击 **Create admin**。
2. 在 **관리 > 설정**（管理 > 设置）中点击 **회사 고르기**（选择服务商）。选好 AI 服务商，粘贴密钥，再点击 **확인하고 저장**（检查并保存）。
3. 在 **관리 > 토큰**（管理 > 令牌）中点击 **새 토큰**（新建令牌）。填写名称，创建后复制。令牌只显示一次。

**3. 接入 Claude Code。** `laptop` 是这台电脑上代理的名字，可以换成你喜欢的，只能用小写英文字母、数字和连字符。

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server http://localhost:8080 --agent laptop
```

最后一条命令会询问令牌，粘贴即可，输入的字符不会显示。出现 `저장함`（已保存）后，重新打开 Claude Code，试着说：“以后提交信息都用中文写，记住。”

Codex、Antigravity、Hermes 等其他代理见[接入代理](docs/guide/integrations.md)。代理再多，一个令牌也够用。遇到问题请看[故障排查](docs/guide/troubleshooting.md)。

> [!IMPORTANT]
> 记忆保存在你自己的服务器上，但为了整理和搜索，**对话和记忆的文字会发送给你选择的 AI 服务商**。

## 记忆如何生长

<p align="center">
  <img src="docs/assets/steps.png" width="100%" alt="四个场景：代理在对话，松鼠收集橡果，把书摞起来，再把简报交给代理">
</p>

| | 在森林里 | 在 Folio 里 |
|---|---|---|
| **1. 收集** | 倾听对话 | 代理每次回复结束后，把新的对话发送到服务器 |
| **2. 提取** | 捡起橡果 | 每隔几轮对话，以及对话停下来后，把事实、决定和问题提取成一行一条的**笔记** |
| **3. 整理** | 装订成书 | 阅读笔记并修订各主题的**页面**。我们把这一步称为**梦境** |
| **4. 取出** | 递上一页 | 会话开始时提供一页关于你和你的偏好的**简报**；每次提问时只提供几条相关记忆 |

通过插件接入时，第 1 步和第 4 步会自动进行。通过 MCP 接入的代理需要自己调用记忆工具。

用于整理和搜索的 AI 可从 OpenAI、Anthropic、Gemini 和 Voyage 中选择。详情见[层级图](docs/assets/memory-layers.zh-CN.png)和[工作原理文档](docs/guide/how-it-works.md)。

## 代理之间还能写信

<p align="center">
  <img src="docs/assets/inbox.gif" width="100%" alt="松鼠带着信件在两个代理的信箱之间来回奔跑的动画">
</p>

不用再从一个窗口复制到另一个窗口，用[信箱](docs/guide/inbox.md)寄过去就好。代理的名字就是地址。在 Claude Code 中，收到回信后，休息中的会话会接着工作。Codex 和 Antigravity 会在你下次提问时提示有新信件。

> “给 home-server 写信，请它确认一下改过的部署设置”

## 与 mem0 有什么不同

[mem0](https://github.com/mem0ai/mem0) 是优秀的开源记忆工具，Folio 也是在使用 mem0 的过程中诞生的。
**mem0 是装进应用里的记忆组件，Folio 则是你和代理们一起写的笔记本。**

| | mem0 | Folio |
|---|---|---|
| **谁的记忆** | 主要是你所开发应用的用户 | 你自己，以及你的代理 |
| **记忆是什么** | 从对话中提取的一条条事实 | 汇总事实后写成的主题页面 |
| **出现新事实时** | 作为新记忆添加 | 存为笔记，并改写相关页面，同时保留旧版本 |
| **何时取出** | 应用搜索时。Claude Code 插件还会在新会话的第一次提问时搜索 | 会话开始时先给摘要，每次提问时再给相关记忆 |

如果想为应用的每个用户添加记忆，mem0 更合适。如果希望自己使用的代理们共同记住你，就选 Folio。

## 读得少，记得准

我们让三个系统回答了公开基准 LoCoMo 的 1,540 个问题（Folio 0.13.0 于 2026-12-28 测量，其余两个于 2026-12-21 测量）。问题、回答模型和评分方式相同，而生成和搜索记忆所用的模型因系统而异。
正确率最高的是 Hindsight，而 **Folio 只读了它五分之一的内容，就答对了 83.6%。**

<p align="center">
  <img src="docs/assets/benchmark-locomo.zh-CN.png" width="100%" alt="LoCoMo 正确率、每个问题的 token 与搜索时间对比">
</p>

| | 正确率 | 每个问题的 token | 搜索时间（中位数） |
|---|---:|---:|---:|
| Hindsight（开源版） | **88.4%** | 45,312 | 7.9 秒 |
| **Folio** | 83.6% | 8,930 | 0.5 秒 |
| mem0（开源版） | 61.0% | **2,885** | **0.2 秒** |

83.6% 是同时搜索整理后的页面和原始笔记时的成绩。每次提问时自动进行的搜索返回的是页面，这种方式的成绩是 55.0%。本次测试把对话原文整段存为笔记，因此没有测量把事实提取成一行的步骤。每个系统只运行了一次，测试条件也与 mem0 公布的云端版成绩不同。
复现方法见[基准测试文档](docs/guide/benchmark.md)。

## 文档

文档和应用界面目前只有韩语版。

| 文档 | 内容 |
|---|---|
| [让代理来安装](docs/guide/agent-install.md) | 要粘贴的文字，以及代理遵循的步骤 |
| [快速开始](docs/guide/quickstart.md) | 启动服务器、接入 Claude Code、试用 |
| [接入代理](docs/guide/integrations.md) | 插件、MCP、命令行、Python |
| [MCP](docs/guide/mcp.md) · [CLI](docs/guide/cli.md) | 全部工具和命令 |
| [使用方法](docs/guide/usage.md) | Python 示例 |
| [信箱](docs/guide/inbox.md) | 代理之间互相写信 |
| [自托管指南](selfhost/README.md) | 更新、备份、域名 |
| [故障排查](docs/guide/troubleshooting.md) · [常见问题](docs/guide/faq.md) | 出问题时怎么办，以及费用 |

## 一起照料

问题和建议请提交到 [Issues](https://github.com/KMGeon/Folio/issues)。开发方法见 [`CONTRIBUTING.md`](CONTRIBUTING.md)，变更记录见 [`CHANGELOG.md`](CHANGELOG.md)，安全问题的报告方式见 [`SECURITY.md`](SECURITY.md)。

许可证为 [Apache License 2.0](LICENSE)。随附字体的许可证见 [`NOTICE`](NOTICE)。

<p align="center">
  <img src="docs/assets/end.png" width="100%" alt="黄昏的森林里，松鼠和代理们并排站着">
</p>

<p align="center"><strong>今天种下，下次对话就记得。</strong></p>
