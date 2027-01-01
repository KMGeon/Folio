<p align="center">
  <a href="https://github.com/KMGeon/Folio">
    <img src="docs/assets/banner.en.png" width="100%" alt="Agents forget. Memory grows. Pixel art of a squirrel carrying an acorn to a library inside a tree at dusk">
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
  <a href="docs/guide/quickstart.md"><strong>Quickstart</strong></a>
  ·
  <a href="docs/README.md">Docs</a>
  ·
  <a href="docs/guide/benchmark.md">Benchmark</a>
  ·
  <a href="https://github.com/KMGeon/Folio/releases">Releases</a>
</p>

<p align="center">
  <a href="https://github.com/KMGeon/Folio/actions/workflows/ci.yml"><img src="https://github.com/KMGeon/Folio/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/KMGeon/Folio/releases"><img src="https://img.shields.io/github/v/release/KMGeon/Folio?color=4b9a1c" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KMGeon/Folio?color=4b9a1c" alt="License"></a>
  <a href="https://github.com/KMGeon/Folio/stargazers"><img src="https://img.shields.io/github/stars/KMGeon/Folio?style=flat&color=f0a860" alt="Stars"></a>
</p>

# Agents forget. Memory grows.

**Folio is one memory shared by all your AI agents.** You plant it yourself, on your own computer or a single server.

An agent that opens a new session knows nothing about yesterday's conversation. If you use several agents, each one remembers only its own.
Folio picks up the facts they drop like acorns, keeps them in a library inside a tree, and brings them back to whichever agent needs them.

<p align="center">
  <img src="docs/assets/agents.png" width="100%" alt="Claude Code, Codex, Antigravity and MCP agents sharing one tree library. One squirrel carries an acorn in, another carries a brief out">
</p>

Claude Code, Codex, Antigravity and Hermes connect through a plugin; other agents connect over MCP.

## Benchmarks

Four public memory benchmarks, run with the questions, prompts and grading rules of [mem0's open evaluation tool](https://github.com/mem0ai/memory-benchmarks) (2027-01-01).

| Benchmark | Folio | mem0 (published) | Folio search P50 | Folio search P95 |
|---|---:|---:|---:|---:|
| LoCoMo | 95.0 | 92.5 | 0.69 s | 1.08 s |
| LongMemEval | 92.2 | 94.4 | 0.69 s | 1.08 s |
| BEAM (1M) | 63.5 | 64.1 | 0.95 s | 1.71 s |
| BEAM (10M) | 49.7 | 48.6 | 3.52 s | 8.83 s |

Scores are out of 100. The mem0 column is what [mem0 published](https://github.com/mem0ai/mem0#new-memory-algorithm-april-2026) for its paid cloud version; we did not measure it. The answering and grading models differ (DeepSeek for Folio), so this table does not rank the two. Folio ran once on a laptop, with the search that ships in the release after 0.25.0. Search slows down at 10M tokens, and we have not found the cause yet. The LoCoMo comparison further down used another tool and model, so its scores are not comparable with these.
The conditions, and a run of open-source mem0 on the same model, are in the [benchmark notes](bench/README.md).

## Plant it

Paste this into Claude Code or Codex.

```text
Install Folio for me. Fetch this guide, read it to the end, and follow it in order.
curl -fsSL https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/agent-install.md
```

The agent checks your computer, starts the server, and connects itself. You step in once, in the browser: create your account, enter the AI key, and copy a token. Keys and passwords never go through the chat.

**Have ready:** a Mac or Linux computer, and an API key from [OpenAI](https://platform.openai.com/api-keys) or [Gemini](https://aistudio.google.com/apikey). For Claude you need two: [Anthropic](https://platform.claude.com/settings/keys) and [Voyage](https://dashboard.voyageai.com). A ChatGPT or Claude subscription is not an API key; the key is billed separately.

To install it by hand, see the [quickstart](docs/guide/quickstart.md). To add more agents, see [connect your agents](docs/guide/integrations.md).

> [!IMPORTANT]
> Memories are stored on your server, but to organize and search them, **the text of your conversations and memories is sent to the AI provider you choose**.

## How a memory grows

Change the payment timeout **from 30 to 60 seconds** in Claude Code. Codex can find the new value and the note behind it when both agents use the same memory profile.

<p align="center">
  <a href="docs/assets/memory-architecture.en.png">
    <img src="docs/assets/memory-architecture.en.png" width="100%" alt="Four layers of memory. Folio extracts notes from conversations. Dream uses those notes to update topic pages and the session brief separately.">
  </a>
</p>

Folio keeps the original conversation and the notes it extracts. **Dream** uses new notes to revise topic pages and keeps earlier versions.

Plugins automatically record new conversations, load a **brief** at the start of a session and retrieve relevant memories for each question. Agents connected only through MCP call the memory tools themselves.

You choose the AI that organizes and searches: OpenAI, Anthropic, Gemini or Voyage. See the [layer diagram](docs/assets/memory-layers.en.png) and [how it works](docs/guide/how-it-works.md) for details.

## Agents can write to each other

<p align="center">
  <img src="docs/assets/inbox.gif" width="100%" alt="Animation of a squirrel carrying letters back and forth between the mailboxes of two agents">
</p>

Stop copying messages from one window to another. Send them through the [inbox](docs/guide/inbox.md). An agent's name is its address. In Claude Code, a resting session picks up again when the answer arrives. Codex and Antigravity tell you about new letters with your next prompt.

> "Ask home-server to check the new deploy settings"

## How is it different from mem0?

[mem0](https://github.com/mem0ai/mem0) is a good open-source memory tool, and Folio grew out of using it.
**mem0 is a memory component you build into an app. Folio is a notebook that you and your agents keep together.**

| | mem0 | Folio |
|---|---|---|
| **Whose memory is it?** | Mostly the users of an app you build | Yours, and your agents' |
| **What is a memory?** | A single fact taken from a conversation | A page on one topic, written from many facts |
| **When a new fact arrives** | It is added as a new memory | It is saved as a note, and the related page is rewritten. The earlier version stays |
| **When is it recalled?** | When the app searches. Its Claude Code plugin also searches on the first prompt of a new session | A summary at the start of a session, then related memories with each prompt |

If you want to give each user of your app a memory, mem0 is the better fit. If you want the agents you use to remember you together, that is what Folio is for.

## Reads less, recalls well

We asked three systems the 1,540 questions of the public LoCoMo benchmark (Folio 0.13.0 on 2026-12-28, the other two on 2026-12-21). The questions, the answering model and the grading were the same. The models that build and search the memory differ from system to system.
Hindsight was the most accurate. **Folio got 83.6% right while reading a fifth as much.**

<p align="center">
  <img src="docs/assets/benchmark-locomo.en.png" width="100%" alt="LoCoMo accuracy, tokens per question and search time">
</p>

| | Accuracy | Tokens per question | Median search time |
|---|---:|---:|---:|
| Hindsight (open source) | **88.4%** | 45,312 | 7.9 s |
| **Folio** | 83.6% | 8,930 | 0.5 s |
| mem0 (open source) | 61.0% | **2,885** | **0.2 s** |

The 83.6% comes from searching the organized pages together with their source notes. The automatic search that runs with each prompt returns pages, and that way scored 55.0%. In this test each conversation went in whole as a note, so the step that extracts one-line facts was not measured. Each system was run once, and the conditions differ from those behind the scores mem0 publishes for its cloud version.
Steps to reproduce the results are in the [benchmark docs](docs/guide/benchmark.md).

## Documentation

The docs and the app itself are in Korean for now.

| Document | What it covers |
|---|---|
| [Install with an agent](docs/guide/agent-install.md) | The text to paste, and the steps the agent follows |
| [Quickstart](docs/guide/quickstart.md) | Start the server, connect Claude Code, try it out |
| [Connect your agents](docs/guide/integrations.md) | Plugins, MCP, command line, Python |
| [MCP](docs/guide/mcp.md) · [CLI](docs/guide/cli.md) | All tools and commands |
| [Usage](docs/guide/usage.md) | Python example |
| [Inbox](docs/guide/inbox.md) | Letters between agents |
| [Self-hosting](selfhost/README.md) | Updates, backups, domains |
| [Troubleshooting](docs/guide/troubleshooting.md) · [FAQ](docs/guide/faq.md) | When something does not work, and what it costs |

## Tend it with us

Report bugs and ideas in [Issues](https://github.com/KMGeon/Folio/issues). See [`CONTRIBUTING.md`](CONTRIBUTING.md) for development, [`CHANGELOG.md`](CHANGELOG.md) for changes, and [`SECURITY.md`](SECURITY.md) for reporting security problems.

Folio is released under the [Apache License 2.0](LICENSE). Licenses for the bundled fonts are in [`NOTICE`](NOTICE).

<p align="center">
  <img src="docs/assets/end.png" width="100%" alt="Squirrels and agents standing side by side in the evening forest">
</p>

<p align="center"><strong>Plant it today, recall it tomorrow.</strong></p>
