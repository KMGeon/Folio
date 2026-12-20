// Server answers for /api/tokens and /api/jobs*, from the server's OpenAPI document (./schemas.ts).
// The memory API shapes live in ./memory.ts.

import type { ServerSchemas } from "./schemas";

/** What a token may do, as `POST /api/tokens` takes it: `memory`, or `jobs:report` (reports job runs only). */
export type TokenScope = NonNullable<ServerSchemas["CreateToken"]["scopes"]>[number];

export type ApiTokenInfo = ServerSchemas["TokenInfo"];
/** Returned once, when a token is created. `token` is never shown again. */
export type CreatedToken = ServerSchemas["CreatedToken"];

// ---------- scheduled jobs (GET /api/jobs) ----------

/**
 * How a job is doing, as the server judged it. `missed`: a slot passed with no run.
 * `stuck`: a run has gone on far past its limit.
 */
export type JobState = ServerSchemas["ScheduledJob"]["state"];
/** `missed` rows stand for a slot nobody showed up for. */
export type JobRunStatus = ServerSchemas["JobRun"]["status"];
export type JobRun = ServerSchemas["JobRun"];
/** A job of the catalog. Every job in the catalog is active: the server is the source of truth. */
export type ScheduledJob = ServerSchemas["ScheduledJob"];
/** A machine whose own scheduler starts jobs. */
export type JobHost = ServerSchemas["JobHost"];
export type JobsOverview = ServerSchemas["JobsOverview"];

// ---------- scheduled jobs over time (GET /api/jobs/timeline) ----------

/**
 * How one slot of a schedule went. `stuck`: its run never reported an end.
 * `waiting`: its time has come and the server has not judged it yet.
 * `upcoming`: still ahead. `none`: nobody was watching the job then.
 */
export type JobMarkStatus = ServerSchemas["JobMark"]["status"];
export type JobMark = ServerSchemas["JobMark"];
export type JobLane = ServerSchemas["JobLane"];
export type JobTimeline = ServerSchemas["JobTimeline"];
export type JobTimelineSpan = JobTimeline["span"];
