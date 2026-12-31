"""The programs agents run in, by the name they send as `X-Agent-Tool` (memory/sdk and integrations/ set it)."""

# How the request was made, not which program the agent is: the command line and the stdio MCP bridge
# (memory/sdk cli.py, mcp_stdio.py) run inside or beside any program.
NOT_A_PROGRAM = frozenset({"cli", "mcp"})
