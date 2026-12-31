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

## Plant it

| You need | Details |
|---|---|
| A computer | macOS (Apple silicon or Intel) or Linux. Windows with WSL 2 has not been tested yet. About 2 GB of memory and 5 GB of disk |
| Docker | [Docker Desktop](https://docs.docker.com/get-docker/), or Docker Engine with Compose v2 |
| Python 3.10 or later | On the computer your agent runs on. macOS comes with 3.9, so check `python3 --version` first |
| An AI API key | One key from [OpenAI](https://platform.openai.com/api-keys) or [Gemini](https://aistudio.google.com/apikey), or two for Claude: [Anthropic](https://platform.claude.com/settings/keys) and [Voyage](https://dashboard.voyageai.com). A ChatGPT or Claude subscription is not an API key. The key is created and billed separately |

### Let your agent install it

Paste this into Claude Code or Codex.

```text
Install Folio for me. First fetch the guide with the command below, read it to the end, and follow it in order.
curl -fsSL https://raw.githubusercontent.com/KMGeon/Folio/main/docs/guide/agent-install.md
```

The agent checks your computer, starts the server, and connects itself. You step in once, in the browser: create your account, enter the AI key, and copy a token. Keys and passwords never go through the chat. The guide it follows is [here](docs/guide/agent-install.md).

### Or install it yourself

**1. Start the server.** The first run downloads the images and takes a few minutes. It ends by printing an address and a **setup code**.

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio && ./setup.sh
```

**2. Do three things in the browser.** After you sign in, the app is in Korean, so the button names are given as they appear.

1. Open http://localhost:8080/login. Enter the setup code, a username and a password of 12 or more characters, then press **Create admin**.
2. Go to **관리 > 설정** (Admin > Settings) and press **회사 고르기** (Choose a provider). Pick your AI provider, paste the key, and press **확인하고 저장** (Check and save).
3. Go to **관리 > 토큰** (Admin > Tokens) and press **새 토큰** (New token). Enter a name, create it, and copy it. A token is shown only once.

**3. Connect Claude Code.** `laptop` is the name of this computer's agent. Change it to anything made of lowercase letters, digits and hyphens.

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server http://localhost:8080 --agent laptop
```

The last command asks for the token. Paste it; nothing shows as you type. When it prints `저장함` (saved), open a new Claude Code session and say "Write commit messages in English from now on. Remember that."

For Codex, Antigravity, Hermes and others, see [connect your agents](docs/guide/integrations.md). One token is enough for all of them. If something does not work, see [troubleshooting](docs/guide/troubleshooting.md).

> [!IMPORTANT]
> Memories are stored on your server, but to organize and search them, **the text of your conversations and memories is sent to the AI provider you choose**.

## How a memory grows

<p align="center">
  <img src="docs/assets/steps.png" width="100%" alt="Four scenes: an agent talks, a squirrel gathers acorns, another stacks books, and a brief is handed to an agent">
</p>

| | In the forest | In Folio |
|---|---|---|
| **1. Collect** | Listen to the conversation | Each time an agent finishes a reply, the new part of the conversation is sent to the server |
| **2. Extract** | Pick up the acorns | Every few turns, and once the conversation goes quiet, facts, decisions and problems become one-line **notes** |
| **3. Organize** | Bind them into books | The server reads the notes and revises the **page** for each topic. We call this step the **dream** |
| **4. Recall** | Hand over one sheet | A session starts with the **brief**, one page about you and your preferences, and each prompt brings in a few related memories |

Steps 1 and 4 happen on their own when you connect through a plugin. An agent connected over MCP calls the memory tools itself.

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
