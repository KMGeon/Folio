import { describe, expect, test } from "vitest";

import { INSTALL_WAYS, type InstallOption } from "./snippets";

const ORIGIN = "https://folio.example.com";
const MEMORY = `${ORIGIN}/memory`;

const OPTIONS = INSTALL_WAYS.flatMap((w) => w.options);
const codesOf = (id: InstallOption["id"]) =>
  OPTIONS.find((o) => o.id === id)!
    .steps(ORIGIN)
    .flatMap((s) => (s.code ? [s.code] : []));

describe("install snippets", () => {
  test("offers three ways, each with its own tabs", () => {
    expect(INSTALL_WAYS.map((w) => [w.title, w.options.map((o) => o.label)])).toEqual([
      ["에이전트 플러그인", ["Claude Code", "Codex", "Antigravity"]],
      ["SDK · API", ["Python", "명령줄", "cURL"]],
      ["MCP", ["주소로 붙이기", "명령으로 붙이기"]],
    ]);
  });

  test.each(OPTIONS.map((o) => o.id))("%s starts with a token, names this server and never holds a real token", (id) => {
    const [first] = OPTIONS.find((o) => o.id === id)!.steps(ORIGIN);
    expect(first.link?.href).toBe("/tokens?new=1");
    expect(first.code).toBeUndefined();
    const all = codesOf(id).join("\n");
    expect(all).toContain(ORIGIN);
    expect(all).not.toMatch(/folio_[A-Za-z0-9]{43}/);
  });

  test("Claude Code installs folio-memory and logs in to the site (the CLI adds /memory itself)", () => {
    const codes = codesOf("claude-code");
    expect(codes[0]).toBe("claude plugin marketplace add KMGeon/Folio\nclaude plugin install folio-memory@folio-memory");
    expect(codes[1]).toMatch(/\/bin\/folio-memory \| sort -V \| tail -1\)" login --server https:\/\/folio\.example\.com$/);
  });

  test("Codex installs folio-memory, logs in from its own cache and asks to trust the hooks", () => {
    const codes = codesOf("codex");
    expect(codes[0]).toBe("codex plugin marketplace add KMGeon/Folio\ncodex plugin add folio-memory@folio-memory");
    expect(codes[1]).toMatch(/~\/\.codex\/plugins\/cache\/.*login --server https:\/\/folio\.example\.com$/);
    expect(codes[2]).toBe("/hooks");
  });

  test("Antigravity runs the repository's install script and logs in from the same folder", () => {
    const codes = codesOf("antigravity");
    expect(codes[0]).toContain("cd Folio/plugins/antigravity\n./install.sh");
    expect(codes[1]).toBe(`python3 bin/folio-memory login --server ${ORIGIN}`);
  });

  test("Python installs the package, logs in, then keeps the token out of the code", () => {
    const [install, login, add, find] = codesOf("python");
    expect(install).toBe('pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"');
    expect(login).toBe(`folio-memory login --server ${ORIGIN}`);
    expect(add).toContain("from folio_memory import MemoryClient");
    expect(add + find).not.toContain("<토큰>");
  });

  test("MCP by address points at /memory/mcp with the token placeholder", () => {
    expect(JSON.parse(codesOf("mcp-url")[0]).mcpServers["folio-memory"]).toEqual({
      type: "http",
      url: `${MEMORY}/mcp`,
      headers: { Authorization: "Bearer <토큰>" },
    });
  });

  test("MCP by command runs the installed command and holds no token", () => {
    expect(JSON.parse(codesOf("mcp-command")[2]).mcpServers["folio-memory"]).toEqual({
      command: "folio-memory",
      args: ["mcp"],
    });
  });

  test("cURL has three calls, each with the token header", () => {
    const calls = codesOf("curl");
    expect(calls).toHaveLength(3);
    for (const call of calls) expect(call).toContain('-H "Authorization: Bearer <토큰>"');
    expect(calls[0]).toContain(`${MEMORY}/health`);
    expect(calls[1]).toContain(`${MEMORY}/api/memory/episodes`);
    expect(calls[2]).toContain(`${MEMORY}/api/memory/recall`);
  });
});
