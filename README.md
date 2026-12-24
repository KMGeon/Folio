<p align="center">
  <a href="https://github.com/KMGeon/Folio">
    <img src="docs/assets/banner.en.png" width="800" alt="Folio - self-hosted memory for AI agents">
  </a>
</p>

<p align="center">
  <strong>English</strong>
  ·
  <a href="README.ko.md">한국어</a>
  ·
  <a href="README.ja.md">日本語</a>
  ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="docs/quickstart.md"><strong>Quickstart</strong></a>
  ·
  <a href="docs/README.md">Docs</a>
  ·
  <a href="docs/benchmark.md">Benchmark</a>
  ·
  <a href="https://github.com/KMGeon/Folio/releases">Releases</a>
</p>

<p align="center">
  <a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/KMGeon/Folio/releases"><img src="https://img.shields.io/github/v/release/KMGeon/Folio?color=3b48cc" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KMGeon/Folio" alt="License"></a>
  <a href="https://github.com/KMGeon/Folio/commits/main"><img src="https://img.shields.io/github/commit-activity/m/KMGeon/Folio" alt="Commit activity"></a>
  <a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat" alt="Stars"></a>
</p>

# Introduction

Folio is **one memory shared by all your AI agents**. You run it yourself, on your own computer or a single server.

An agent that opens a new session knows nothing about yesterday's conversation. If you use several agents, each one remembers only its own.
Folio collects those conversations in one place, organizes them by topic, and hands back only what the next conversation needs. Claude Code and Antigravity connect through a plugin; Codex and other agents connect over MCP.

![Scattered agents, one memory](docs/assets/agents.en.png)

## How is it different from mem0?

[mem0](https://github.com/mem0ai/mem0) is a good open-source memory tool, and Folio grew out of using it. The two see memory differently.
**mem0 is a memory component you build into an app. Folio is a notebook that you and your agents keep together.**

| | mem0 | Folio |
|---|---|---|
| **Whose memory is it?** | Mostly the users of an app you build | Yours, and your agents' |
| **What is a memory?** | A single fact taken from a conversation | A page on one topic, written from many facts |
| **When a new fact arrives** | It is added as a new memory | It is saved as a note, and the related page is rewritten. The earlier version stays |
| **When is it recalled?** | When the app searches | A summary at the start of a session, then related memories with each prompt |

Folio is built on three beliefs.

- **Organizing memory matters more than piling it up.** The way a person turns scattered memos into a clean notebook, the server reads conversations in the background and revises its pages.
- **How you changed your mind is also memory.** Folio keeps earlier versions next to the current conclusion, so it can answer "why did we do it that way before?"
- **Agents should be able to talk to each other.** Beyond reading the same memory, they send each other letters through the [inbox](docs/inbox.md).

If you want to give each user of your app a memory, mem0 is the better fit. If you want the agents you use to remember you together, that is what Folio is for.

## Benchmark

We asked three systems the 1,540 questions of the public LoCoMo benchmark under the same conditions (2026-12-21).

| | Accuracy | Tokens per question | Median search time |
|---|---:|---:|---:|
| Hindsight (open source) | **88.4%** | 45,312 | 7.9 s |
| **Folio** | 82.7% | 8,726 | 0.6 s |
| mem0 (open source) | 61.0% | **2,885** | **0.2 s** |

<p align="center">
  <img src="docs/assets/benchmark-locomo.en.png" alt="LoCoMo accuracy, tokens per question and search time" width="100%">
</p>

Hindsight is the most accurate. Folio reaches 82.7% with one fifth of its tokens.
That score comes from searching the organized pages together with their source notes. With pages alone, it drops to 36.6%. Each system was run once, and the conditions differ from those behind the scores mem0 publishes for its cloud version.
Full results and steps to reproduce them are in the [benchmark docs](docs/benchmark.md).

## How it works

![Folio memory layers](docs/assets/memory-layers.en.png)

1. **Collect**: each time an agent finishes a reply, the new part of the conversation is sent to the server.
2. **Extract**: once the conversation goes quiet, facts, decisions and problems are pulled out as one-line notes.
3. **Organize**: the server reads the notes and revises the pages for each topic. We call this step the **dream**.
4. **Recall**: a session starts with a one-page summary called the brief, and each prompt brings in a few related memories.

You choose the AI that organizes and searches: OpenAI, Anthropic, Gemini or Voyage. Memories are stored on your server, but **the text of your conversations and memories is sent to the AI provider you choose**.
See [how it works](docs/how-it-works.md) for details.

## Documentation

The docs and the web interface are currently in Korean only.

| Document | What it covers |
|---|---|
| [Quickstart](docs/quickstart.md) | Start the server, connect Claude Code, try it out |
| [Connect your agents](docs/integrations.md) | Plugins, MCP, command line, Python |
| [MCP](docs/mcp.md) · [CLI](docs/cli.md) | All tools and commands |
| [Usage](docs/usage.md) | Python example |
| [Inbox](docs/inbox.md) | Letters between agents |
| [Self-hosting](selfhost/README.md) | Updates, backups, domains |

## Contributing

Report bugs and ideas in [Issues](https://github.com/KMGeon/Folio/issues). See [`CONTRIBUTING.md`](CONTRIBUTING.md) for development, [`CHANGELOG.md`](CHANGELOG.md) for changes, and [`SECURITY.md`](SECURITY.md) for reporting security problems.

## License

[Apache License 2.0](LICENSE). Licenses for the bundled fonts are in [`NOTICE`](NOTICE).
