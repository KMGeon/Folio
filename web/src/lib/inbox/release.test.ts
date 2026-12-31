import { describe, expect, test } from "vitest";

import type { InboxRelease } from "@/lib/api/inbox";
import { agent } from "@/components/inbox/test-fixtures";

import { RELEASE_LABELS, SILENT_AFTER_MS, releaseState, releaseTarget } from "./release";

const PRESSED = "2026-12-21T08:00:00Z";
const RELEASE: InboxRelease = {
  plugin_version: "0.4.0",
  handoff_version: 1,
  released_at: PRESSED,
  released_by: "owner",
  latest_plugin_version: "0.4.0",
};
const SOON = new Date(Date.parse(PRESSED) + 60_000);
const LATER = new Date(Date.parse(PRESSED) + SILENT_AFTER_MS + 60_000);

describe("releaseState", () => {
  test("none before anybody pressed the button", () => {
    expect(releaseState(agent({ name: "laptop", version: "0.4.0", check_ok: true }), undefined, SOON)).toBe("none");
    expect(releaseState(agent({ name: "laptop" }), { ...RELEASE, plugin_version: null, released_at: null }, SOON)).toBe("none");
  });

  test("ok when the plugin reports the wanted version and a passing check", () => {
    const mac = agent({ name: "laptop", version: "0.4.0", check_ok: true, checked_at: "2026-12-21T08:05:00Z" });
    expect(releaseTarget(mac)).toBe("plugin");
    expect(releaseState(mac, RELEASE, LATER)).toBe("ok");
  });

  test("ok when an instructions agent reports the wanted instructions version", () => {
    const bot = agent({ name: "research-bot", handoff_version: 1, check_ok: true, checked_at: "2026-12-21T08:10:00Z" });
    expect(releaseTarget(bot)).toBe("handoff");
    expect(releaseState(bot, RELEASE, LATER)).toBe("ok");
  });

  test("failed wins over everything when the last check failed", () => {
    const mac = agent({ name: "home-server", version: "0.4.0", check_ok: false, check_detail: "claude 명령을 찾지 못함" });
    expect(releaseState(mac, RELEASE, SOON)).toBe("failed");
  });

  test("waiting while an older version reports, or before 30 minutes of silence", () => {
    const old = agent({ name: "home-server", version: "0.3.2", check_ok: true, checked_at: "2026-12-21T08:01:00Z" });
    expect(releaseState(old, RELEASE, LATER)).toBe("waiting"); // it answered after the press: the update runs next session
    expect(releaseState(agent({ name: "codex" }), RELEASE, SOON)).toBe("waiting");
  });

  test("silent when nothing came for 30 minutes after the press", () => {
    expect(releaseState(agent({ name: "codex" }), RELEASE, LATER)).toBe("silent");
    const stale = agent({ name: "research-bot", handoff_version: null, checked_at: "2026-12-20T00:00:00Z", check_ok: true });
    expect(releaseState(stale, RELEASE, LATER)).toBe("silent");
  });

  test("every state has a label", () => {
    expect(Object.keys(RELEASE_LABELS).sort()).toEqual(["failed", "none", "ok", "silent", "waiting"]);
  });
});
