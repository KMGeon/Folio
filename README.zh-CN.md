<p align="center">
  <a href="https://github.com/KMGeon/Folio">
    <img src="docs/assets/banner.en.png" width="800" alt="Folio - 面向 AI 代理的自托管记忆服务器">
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
  <a href="docs/quickstart.md"><strong>快速开始</strong></a>
  ·
  <a href="docs/README.md">文档</a>
  ·
  <a href="docs/benchmark.md">基准测试</a>
  ·
  <a href="https://github.com/KMGeon/Folio/releases">发布版本</a>
</p>

<p align="center">
  <a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/KMGeon/Folio/releases"><img src="https://img.shields.io/github/v/release/KMGeon/Folio?color=3b48cc" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KMGeon/Folio" alt="License"></a>
  <a href="https://github.com/KMGeon/Folio/commits/main"><img src="https://img.shields.io/github/commit-activity/m/KMGeon/Folio" alt="Commit activity"></a>
  <a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat" alt="Stars"></a>
</p>

# 简介

Folio 是**你的所有 AI 代理共用的一份记忆**，由你自己部署在个人电脑或一台服务器上。

代理每次打开新会话，都不知道昨天聊过什么。如果同时使用多个代理，它们各自只记得自己的对话。
Folio 把这些对话集中到一处，按主题整理，并只取出下一次对话需要的内容。Claude Code 和 Antigravity 通过插件接入，Codex 等其他代理通过 MCP 接入。

![分散的代理，同一份记忆](docs/assets/agents.en.png)

## 与 mem0 有什么不同

[mem0](https://github.com/mem0ai/mem0) 是优秀的开源记忆工具，Folio 也是在使用 mem0 的过程中诞生的。两者对记忆的理解不同。
**mem0 是装进应用里的记忆组件，Folio 则是你和代理们一起写的笔记本。**

| | mem0 | Folio |
|---|---|---|
| **谁的记忆** | 主要是你所开发应用的用户 | 你自己，以及你的代理 |
| **记忆是什么** | 从对话中提取的一条条事实 | 汇总事实后写成的主题页面 |
| **出现新事实时** | 作为新记忆添加 | 存为笔记，并改写相关页面，同时保留旧版本 |
| **何时取出** | 应用搜索时 | 会话开始时先给摘要，每次提问时再给相关记忆 |

Folio 相信三件事。

- **整理记忆比堆积记忆更重要。** 就像人把零散的便条重新写成笔记，服务器会在后台阅读对话并修订页面。
- **想法改变的过程也是记忆。** Folio 不只留下当前结论，也保留旧版本，因此能回答“以前为什么那样做？”
- **代理之间应该能够对话。** 它们不仅读取同一份记忆，还能通过[信箱](docs/inbox.md)直接互相写信。

如果想为应用的每个用户添加记忆，mem0 更合适。如果希望自己使用的代理们共同记住你，就选 Folio。

## 基准测试

我们在相同条件下，让三个系统回答了公开基准 LoCoMo 的 1,540 个问题（2026-12-21）。

| | 正确率 | 每个问题的 token | 搜索时间（中位数） |
|---|---:|---:|---:|
| Hindsight（开源版） | **88.4%** | 45,312 | 7.9 秒 |
| **Folio** | 82.7% | 8,726 | 0.6 秒 |
| mem0（开源版） | 61.0% | **2,885** | **0.2 秒** |

<p align="center">
  <img src="docs/assets/benchmark-locomo.zh-CN.png" alt="LoCoMo 正确率、每个问题的 token 与搜索时间对比" width="100%">
</p>

Hindsight 的正确率最高，Folio 用其五分之一的 token 达到了 82.7%。
这是同时搜索整理后的页面和原始笔记时的成绩。如果只搜索页面，会降到 36.6%。每个系统只运行了一次，测试条件也与 mem0 公布的云端版成绩不同。
完整结果和复现方法见[基准测试文档](docs/benchmark.md)。

## 工作原理

![Folio 记忆层级](docs/assets/memory-layers.zh-CN.png)

1. **收集**：代理每次回复结束后，把新的对话发送到服务器。
2. **提取**：对话停下来后，把事实、决定和问题提取成一行一条的笔记。
3. **整理**：阅读笔记并修订各主题的页面。我们把这一步称为**梦境**。
4. **取出**：会话开始时提供一页摘要，即简报；每次提问时只提供几条相关记忆。

用于整理和搜索的 AI 可从 OpenAI、Anthropic、Gemini 和 Voyage 中选择。记忆保存在你自己的服务器上，但**对话和记忆的文字会发送给你选择的 AI 服务商**。
详情见[工作原理文档](docs/how-it-works.md)。

## 文档

文档和网页界面目前只有韩语版。

| 文档 | 内容 |
|---|---|
| [快速开始](docs/quickstart.md) | 启动服务器、接入 Claude Code、试用 |
| [接入代理](docs/integrations.md) | 插件、MCP、命令行、Python |
| [MCP](docs/mcp.md) · [CLI](docs/cli.md) | 全部工具和命令 |
| [使用方法](docs/usage.md) | Python 示例 |
| [信箱](docs/inbox.md) | 代理之间互相写信 |
| [自托管指南](selfhost/README.md) | 更新、备份、域名 |

## 参与贡献

问题和建议请提交到 [Issues](https://github.com/KMGeon/Folio/issues)。开发方法见 [`CONTRIBUTING.md`](CONTRIBUTING.md)，变更记录见 [`CHANGELOG.md`](CHANGELOG.md)，安全问题的报告方式见 [`SECURITY.md`](SECURITY.md)。

## 许可证

[Apache License 2.0](LICENSE)。随附字体的许可证见 [`NOTICE`](NOTICE)。
