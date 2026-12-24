import { describe, expect, test } from "vitest";

import { START_METHODS, stepsFor, type StartMethod } from "./snippets";

const ORIGIN = "https://folio.example.com";
const MEMORY = `${ORIGIN}/memory`;

const METHODS: StartMethod[] = ["plugin", "mcp", "curl"];

describe("start snippets", () => {
  test("offers the three methods with their names", () => {
    expect(START_METHODS.map((m) => [m.id, m.title])).toEqual([
      ["plugin", "Claude Code 플러그인"],
      ["mcp", "MCP 서버"],
      ["curl", "직접 호출 (curl)"],
    ]);
  });

  test.each(METHODS)("%s starts with making a token", (method) => {
    const [first] = stepsFor(method, ORIGIN);
    expect(first.title).toBe("토큰 만들기");
    expect(first.href).toBe("/tokens?new=1");
    expect(first.code).toBeUndefined();
  });

  test.each(METHODS)("%s code names the server and never holds a real token", (method) => {
    const codes = stepsFor(method, ORIGIN).flatMap((s) => (s.code ? [s.code] : []));
    expect(codes.join("\n")).toContain(method === "plugin" ? ORIGIN : MEMORY);
    for (const code of codes) expect(code).not.toMatch(/folio_[A-Za-z0-9]{43}/);
  });

  test("plugin installs folio-memory and logs in to the site (the CLI adds /memory itself)", () => {
    const codes = stepsFor("plugin", ORIGIN).flatMap((s) => (s.code ? [s.code] : []));
    expect(codes[0]).toBe("claude plugin marketplace add KMGeon/Folio\nclaude plugin install folio-memory@folio-memory");
    expect(codes[1]).toMatch(/\/bin\/folio-memory \| sort -V \| tail -1\)" login --server https:\/\/folio\.example\.com$/);
  });

  test("mcp points at /memory/mcp with the token placeholder", () => {
    const code = stepsFor("mcp", ORIGIN).find((s) => s.code)?.code ?? "";
    expect(JSON.parse(code).mcpServers["folio-memory"]).toEqual({
      type: "http",
      url: "https://folio.example.com/memory/mcp",
      headers: { Authorization: "Bearer <토큰>" },
    });
  });

  test("curl has three calls, each with the token header", () => {
    const calls = stepsFor("curl", ORIGIN).filter((s) => s.code);
    expect(calls).toHaveLength(3);
    for (const call of calls) {
      expect(call.language).toBe("bash");
      expect(call.code).toContain("Authorization: Bearer <토큰>");
    }
    const all = calls.map((c) => c.code).join("\n");
    expect(all).toContain("https://folio.example.com/memory/health");
    expect(all).toContain("https://folio.example.com/memory/api/memory/episodes");
    expect(all).toContain("https://folio.example.com/memory/api/memory/recall");
    expect(all).toContain("주말마다 등산을 합니다");
    expect(all).toContain("주말에 뭐 해?");
  });
});
