"""mem0 Platform API compatibility layer — DEPRECATED, to be removed.

An agent (Hermes) still talks to folio with the official mem0ai `MemoryClient` pointed at
`https://<domain>/mcp`. This package speaks exactly the part of the mem0 Platform API it uses
and maps it onto the memory service, as an anti-corruption layer: nothing mem0-shaped leaks
past it.

| mem0 route                 | here                                               |
|----------------------------|----------------------------------------------------|
| GET  /v1/ping/             | who the token is                                   |
| POST /v3/memories/add/     | memory POST /api/memory/episodes, one event row    |
| GET  /v1/event/{id}/       | that event row (always SUCCEEDED: written at add)  |
| POST /v3/memories/search/  | memory POST /api/memory/recall, as mem0 results    |

Every call is counted per day, route and agent in app.mem0_compat_calls and logged as
`mem0_compat_used`; answers carry `Deprecation: true`. When the count stays at zero, delete
this package, its router line in main.py, and migration 0002's tables.
"""
