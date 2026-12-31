"""The programs agents run in, by the name they send as `X-Agent-Tool` (memory/sdk and integrations/ set it)."""

# How the request was made, not which program the agent is: the command line and the stdio MCP bridge
# (memory/sdk cli.py, mcp_stdio.py) run inside or beside any program.
NOT_A_PROGRAM = frozenset({"cli", "mcp"})

# When an agent that fetches its own letters sees a new one. Only Claude Code has a hook that wakes a
# session at rest (memory/sdk inbox_watch.py); which others look at each question is hooks.py INBOX_EVENTS.
WAKES_ITSELF = frozenset({"claude-code"})
LOOKS_AT_QUESTIONS = frozenset({"codex", "antigravity"})
LOOKS_WHEN_ASKED = frozenset({"kimi"})  # it has the inbox tools but no notice of new letters
