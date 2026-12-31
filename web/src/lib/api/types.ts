// Server answers for /api/tokens and /api/jobs*, from the server's OpenAPI document (./schemas.ts).
// The memory API shapes live in ./memory.ts.

import type { ServerSchemas } from "./schemas";

/** What a token may do, as `POST /api/tokens` takes it: `memory`, or `jobs:report` (reports job runs only). */
export type TokenScope = NonNullable<ServerSchemas["CreateToken"]["scopes"]>[number];

export type ApiTokenInfo = ServerSchemas["TokenInfo"];
/** Returned once, when a token is created. `token` is never shown again. */
export type CreatedToken = ServerSchemas["CreatedToken"];

// ---------- scheduled jobs (GET /api/jobs) ----------

export type JobRun = ServerSchemas["JobRun"];
/** A job of the catalog. Every job in the catalog is active: the server is the source of truth. */
export type ScheduledJob = ServerSchemas["ScheduledJob"];
/** A machine whose own scheduler starts jobs. */
export type JobHost = ServerSchemas["JobHost"];
export type JobsOverview = ServerSchemas["JobsOverview"];
