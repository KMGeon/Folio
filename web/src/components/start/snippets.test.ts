import { describe, expect, test } from "vitest";

import { DOC_PAGES } from "@/content/docs.gen";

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
      ["MCP", ["주소로 붙이기", "명령으로 붙이기", "Hermes"]],
    ]);
  });

  test.each(OPTIONS.map((o) => o.id))("%s starts with a token, names this server and never holds a real token", (id) => {
    const [first] = OPTIONS.find((o) => o.id === id)!.steps(ORIGIN);
    expect(first.link?.href).toBe("/tokens?new=1");
    expect(first.code).toBeUndefined();
    const all = codesOf(id).join("\n");
    expect(all).toContain(ORIGIN);
    expect(all).not.toMatch(/folio_[A-Za-z0-9]{43}/);
    // Pasted as it is, `<이름>` is a redirection to the shell: a command carries an example name instead.
    const commands = OPTIONS.find((o) => o.id === id)!.steps(ORIGIN).filter((s) => s.where === "터미널" && id !== "curl");
    for (const { code } of commands) expect(code).not.toContain("<");
    // One token for every program, and a name for each.
    expect(first.description).toContain("'에이전트 고정'이 '안 함'인 토큰");
    expect(all).toMatch(/--agent laptop|X-Agent-Id: <이름>|"X-Agent-Id": "<이름>"|FOLIO_AGENT=<이름>/);
  });

  test("Claude Code installs folio-memory and logs in to the site (the CLI adds /memory itself)", () => {
    const codes = codesOf("claude-code");
    expect(codes[0]).toBe("claude plugin marketplace add KMGeon/Folio\nclaude plugin install folio-memory@folio-memory");
    expect(codes[1]).toMatch(/\/bin\/folio-memory \| sort -V \| tail -1\)" login --server https:\/\/folio\.example\.com --agent laptop$/);
    expect(codes[1]).toContain('"${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/');
    expect(codes[3]).toBe("FOLIO_MEMORY_AGENT=research-bot claude");
  });

  test("Codex installs folio-memory, logs in from its own cache and asks to trust the hooks", () => {
    const codes = codesOf("codex");
    expect(codes[0]).toBe("codex plugin marketplace add KMGeon/Folio\ncodex plugin add folio-memory@folio-memory");
    expect(codes[1]).toContain('"${CODEX_HOME:-$HOME/.codex}"/plugins/cache/');
    expect(codes[1]).toMatch(/login --server https:\/\/folio\.example\.com --agent laptop$/);
    expect(codes[3]).toBe("FOLIO_MEMORY_AGENT=research-bot codex --no-daemon");
    expect(codes[4]).toBe("/hooks");
    expect(codes[5]).toContain("우편함이 연결됐는지");
  });

  test.each(["claude-code", "codex", "antigravity"] as const)("%s: a device already signed in sets only its name, by the same path as the login", (id) => {
    const [, login, name] = codesOf(id);
    expect(name).toBe(login.replace(/login .*$/, "set-agent laptop"));
    // Installed as a plugin, `folio-memory` alone is no command of the terminal.
    for (const code of codesOf(id)) expect(code).not.toMatch(/^folio-memory /m);
  });

  test("Hermes uses the site root and the documented stdio server without putting the token in YAML", () => {
    const [env, memory, , yaml, test] = codesOf("hermes");
    expect(env).toBe(`FOLIO_BASE_URL=${ORIGIN}\nFOLIO_INBOX_TOKEN=<토큰>\nFOLIO_AGENT=<이름>`);
    // The memory plugin first: the inbox alone would leave Hermes without memories.
    expect(memory).toBe("hermes plugins install KMGeon/Folio/integrations/hermes --enable\nhermes gateway restart");
    expect(DOC_PAGES.hermes.body).toContain(memory);
    expect(yaml).not.toContain("<토큰>");
    expect(DOC_PAGES.hermes.body).toContain(yaml);
    expect(test).toBe("hermes mcp test folio");
  });

  test("Antigravity runs the repository's install script and logs in from the same folder", () => {
    const codes = codesOf("antigravity");
    expect(codes[0]).toContain("cd Folio/integrations/antigravity\n./install.sh");
    expect(codes[1]).toBe(`python3 bin/folio-memory login --server ${ORIGIN} --agent laptop`);
  });

  test("Python installs the package, logs in, then keeps the token out of the code", () => {
    const [install, login, add, find] = codesOf("python");
    expect(install).toBe('python3 -m venv ~/.folio\n. ~/.folio/bin/activate\npython3 -m pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"');
    expect(login).toBe(`folio-memory login --server ${ORIGIN} --agent laptop`);
    expect(add).toContain("from folio_memory import MemoryClient");
    expect(add + find).not.toContain("<토큰>");
  });

  test("MCP by address points at /memory/mcp with the token placeholder", () => {
    expect(JSON.parse(codesOf("mcp-url")[0]).mcpServers["folio-memory"]).toEqual({
      type: "http",
      url: `${MEMORY}/mcp`,
      headers: { Authorization: "Bearer <토큰>", "X-Agent-Id": "<이름>" },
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
    for (const call of calls) expect(call).toContain('-H "Authorization: Bearer <토큰>" \\\n  -H "X-Agent-Id: <이름>"');
    expect(calls[0]).toContain(`${MEMORY}/health`);
    expect(calls[1]).toContain(`${MEMORY}/api/memory/episodes`);
    expect(calls[2]).toContain(`${MEMORY}/api/memory/recall`);
  });
});
