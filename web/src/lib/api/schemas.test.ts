import { describe, expect, expectTypeOf, test } from "vitest";

import type { Me } from "./me";
import { EPISODE_KINDS, episodeKindFrom, type EpisodeKind, type RecallBody } from "./memory";
import type { InboxAgent } from "./inbox";
import type { LibraryCounts, LibraryKind } from "./library";
import type { ScheduledJob, TokenScope } from "./types";

// These are checked by `tsc --noEmit` (the test files are part of the project): the web's
// types are the server's and memory's OpenAPI documents, so a field the server drops or a
// value it no longer takes fails the type check, not the screen.
describe("generated API types", () => {
  test("a job has no enabled flag: every job the server lists is active", () => {
    expectTypeOf<ScheduledJob>().not.toHaveProperty("enabled");
    expectTypeOf<ScheduledJob["next_run_at"]>().toEqualTypeOf<string>();
  });

  test("token scopes are what POST /api/tokens takes", () => {
    expectTypeOf<TokenScope>().toEqualTypeOf<"memory" | "jobs:report">();
  });

  test("the account, the address book and the library follow the server", () => {
    expectTypeOf<Me["role"]>().toEqualTypeOf<"master" | "admin" | "member">();
    expectTypeOf<InboxAgent["receives"]>().toEqualTypeOf<"webhook" | "pull" | "search" | "unknown">();
    expectTypeOf<keyof LibraryCounts>().toEqualTypeOf<LibraryKind>();
  });

  test("memory request shapes come from memory's document", () => {
    expectTypeOf<RecallBody["query"]>().toEqualTypeOf<string>();
    expectTypeOf<EpisodeKind>().toEqualTypeOf<"note" | "event" | "legacy">();
  });
});

describe("episodeKindFrom", () => {
  test("keeps a kind memory knows and drops anything else", () => {
    for (const kind of EPISODE_KINDS) expect(episodeKindFrom(kind)).toBe(kind);
    expect(episodeKindFrom("chat")).toBeUndefined();
    expect(episodeKindFrom("")).toBeUndefined();
    expect(episodeKindFrom(null)).toBeUndefined();
  });
});
