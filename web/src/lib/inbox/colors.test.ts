import { describe, expect, test } from "vitest";

import { AGENT_TONES, assignTones, hashName, toneCss } from "./colors";

describe("hashName", () => {
  test("the same name always gives the same number", () => {
    expect(hashName("muse")).toBe(hashName("muse"));
    expect(hashName("muse")).not.toBe(hashName("hermes"));
    expect(hashName("")).toBeGreaterThanOrEqual(0);
  });
});

describe("assignTones", () => {
  test("a name keeps its colour whatever order the names come in", () => {
    const a = assignTones(["muse", "hermes", "claude-code"]);
    const b = assignTones(["claude-code", "muse", "hermes"]);
    expect([...a.entries()].sort()).toEqual([...b.entries()].sort());
  });

  test("a handful of agents never share a colour", () => {
    const names = ["claude-code", "muse", "hermes", "pickle", "codex", "gemini", "x-develop", "dream"];
    const tones = assignTones(names);
    expect(new Set(tones.values()).size).toBe(names.length);
    for (const index of tones.values()) {
      expect(index).toBeGreaterThanOrEqual(0);
      expect(index).toBeLessThan(AGENT_TONES.length);
    }
  });

  test("the user has its own look and gets no tone", () => {
    expect(assignTones(["me", "muse"]).has("me")).toBe(false);
  });

  test("starts from the colour the name hashes to", () => {
    expect(assignTones(["muse"]).get("muse")).toBe(hashName("muse") % AGENT_TONES.length);
  });
});

describe("toneCss", () => {
  test("uses theme tokens only, mixing two for the in-between tones", () => {
    expect(toneCss(0)).toBe("var(--color-text-info)");
    expect(toneCss(4)).toBe("color-mix(in srgb, var(--color-text-info) 50%, var(--color-text-accent))");
    expect(toneCss(AGENT_TONES.length)).toBe(toneCss(0));
  });

  test("no tone is the red of the unread badge alone", () => {
    expect(AGENT_TONES.every((t) => !(t.length === 1 && t[0].token === "--color-text-error"))).toBe(true);
  });
});
