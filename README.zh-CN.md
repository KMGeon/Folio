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

## 基准测试

我们使用 [mem0 公开的评测工具](https://github.com/mem0ai/memory-benchmarks)，按其原有的问题、提示词和评分标准测量了四项公开的记忆基准（2027-01-01）。

| 基准 | Folio | mem0（公布值） | Folio 搜索 P50 | Folio 搜索 P95 |
|---|---:|---:|---:|---:|
| LoCoMo | 95.0 | 92.5 | 0.69 秒 | 1.08 秒 |
| LongMemEval | 92.2 | 94.4 | 0.69 秒 | 1.08 秒 |
| BEAM (1M) | 63.5 | 64.1 | 0.95 秒 | 1.71 秒 |
| BEAM (10M) | 49.7 | 48.6 | 3.52 秒 | 8.83 秒 |

满分为 100 分。mem0 一列是 [mem0 公布的](https://github.com/mem0ai/mem0#new-memory-algorithm-april-2026)付费云端版成绩，并非由我们测量。回答和评分所用的模型不同（Folio 使用 DeepSeek），因此不能用这张表排名。Folio 在一台笔记本电脑上各运行了一次，使用的是 0.25.0 之后的版本才会包含的搜索。记忆量达到 10M 时搜索会变慢，原因尚未找到。下文的 LoCoMo 对比使用了不同的工具和模型，不能与这里的成绩直接比较。
详细条件，以及用同一模型运行开源版 mem0 的结果，见[基准测试说明](bench/README.md)。

## 种下它

把下面这段文字粘贴到 Claude Code 或 Codex。

```text
请帮我安装 Folio。先用下面的命令获取安装说明，从头到尾读完，再按顺序执行。
curl -fsSL https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/agent-install.md
```

代理会检查电脑、启动服务器，并把自己接入。你只需在浏览器里操作一次：创建账号、填入 AI 密钥、复制令牌。密钥和密码不会写进对话。

**需要准备：** 一台 macOS 或 Linux 电脑，以及一个 [OpenAI](https://platform.openai.com/api-keys) 或 [Gemini](https://aistudio.google.com/apikey) 的 API 密钥。选择 Claude 则需要 [Anthropic](https://platform.claude.com/settings/keys) 和 [Voyage](https://dashboard.voyageai.com) 两个密钥。ChatGPT 或 Claude 的订阅不是 API 密钥，密钥费用另外计算。

想手动安装，请看[快速开始](docs/guide/quickstart.md)；想接入更多代理，请看[接入代理](docs/guide/integrations.md)。

> [!IMPORTANT]
> 记忆保存在你自己的服务器上，但为了整理和搜索，**对话和记忆的文字会发送给你选择的 AI 服务商**。

## 记忆如何生长

在 Claude Code 中把支付等待时间**从 30 秒改为 60 秒**后，使用同一记忆分区的 Codex 也能查到新值和相关依据。

<p align="center">
  <a href="docs/assets/memory-architecture.zh-CN.png">
    <img src="docs/assets/memory-architecture.zh-CN.png" width="100%" alt="记忆的四个层级。Folio 从对话原文中提取笔记，梦境根据笔记分别更新主题页面和简报。">
  </a>
</p>

Folio 保留对话原文和笔记。**梦境**根据新笔记更新主题页面，同时保留旧版本。

插件自动记录新对话，在会话开始时加载**简报**，在提问时检索相关记忆。仅通过 MCP 连接的代理会自行调用记忆工具。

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
