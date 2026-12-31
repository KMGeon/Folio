import { describe, expect, test } from "vitest";

import { API_SECTIONS, ERROR_CODES, buildLlmsTxt, curlFor, memoryBaseUrl } from "./api-docs";
import { API_RESPONSES } from "./api-responses";

const ORIGIN = "https://folio.example.com";

const endpoints = API_SECTIONS.flatMap((s) => s.endpoints);

describe("API docs", () => {
  test("every address a token may call is the memory API through the server, or the inbox", () => {
    for (const ep of endpoints.filter((e) => !e.webOnly)) {
      expect(ep.path.startsWith("/memory/") || ep.path.startsWith("/mcp/inbox")).toBe(true);
    }
  });

  test("memory addresses are memory's own routes under /memory, with nothing rewritten", () => {
    const memory = endpoints.filter((e) => e.path.startsWith("/memory/")).map((e) => e.path.slice("/memory".length));
    for (const path of memory) {
      expect(/^\/(api\/memory\/|api\/sessions\/|mcp$|health$)/.test(path)).toBe(true);
    }
  });

  test("no mem0-shaped or removed address is left", () => {
    const paths = endpoints.map((e) => e.path).join("\n");
    for (const gone of ["/v1/", "/v2/", "/v3/", "/memories", "/entities", "/categories", "/topics", "/api/dream", "/api/mem0"]) {
      expect(paths).not.toContain(gone);
    }
  });

  test("the plugin base is the given site's /memory", () => {
    expect(memoryBaseUrl(ORIGIN)).toBe("https://folio.example.com/memory");
  });

  test("every address shows an answer, and no answer is left over", () => {
    expect(Object.keys(API_RESPONSES).sort()).toEqual(endpoints.map((e) => e.id).sort());
    for (const text of Object.values(API_RESPONSES)) expect(() => JSON.parse(text)).not.toThrow();
  });

  test("ids are unique, so anchors work", () => {
    expect(new Set(endpoints.map((e) => e.id)).size).toBe(endpoints.length);
  });

  test("examples are valid JSON and become curl bodies", () => {
    for (const ep of endpoints.filter((e) => e.example)) {
      expect(() => JSON.parse(ep.example!)).not.toThrow();
      expect(curlFor(ep, ORIGIN)).toContain(`-d '${JSON.stringify(JSON.parse(ep.example!))}'`);
    }
  });

  test("curl goes to the full address with the token placeholder", () => {
    const recall = endpoints.find((e) => e.id === "recall")!;
    expect(curlFor(recall, ORIGIN)).toContain(`curl -X POST ${ORIGIN}/memory/api/memory/recall`);
    expect(curlFor(recall, ORIGIN)).toContain(`-H "Authorization: Bearer <토큰>"`);
  });

  test("moved memories (legacy) are said to stay out of the dream, where they are written and where they are read", () => {
    const kind = (id: string) => [...(endpoints.find((e) => e.id === id)?.body ?? []), ...(endpoints.find((e) => e.id === id)?.query ?? [])].find((p) => p.name === "kind")?.description;
    expect(kind("episode-add")).toContain("정리하지 않으려 할 때만");
    for (const id of ["episode-add", "episodes"]) expect(kind(id)).toContain("드림과 하루 정리에 들어가지 않");
  });

  test("an inbox call says who is asking; a memory call may leave it out", () => {
    const curl = (id: string) => curlFor(endpoints.find((e) => e.id === id)!, ORIGIN);
    expect(curl("inbox-send")).toContain('-H "X-Agent-Id: <이름>"');
    expect(curl("recall")).not.toContain("X-Agent-Id");
  });

  test("the addresses only a browser may call are the ones the server keeps from tokens", () => {
    expect(endpoints.filter((e) => e.webOnly).map((e) => `${e.method} ${e.path}`)).toEqual([
      "POST /api/tokens",
      "POST /api/inbox/agents",
      "POST /api/inbox/agents/{agent}/retire",
      "POST /api/inbox/agents/{agent}/restore",
    ]);
  });

  test("the error table covers what the agent and token addresses answer", () => {
    const meaning = (status: number) => ERROR_CODES.find((e) => e.status === status)?.meaning;
    expect(meaning(409)).toMatch(/이미 있는 이름.*꺼 둔 에이전트/);
    expect(meaning(503)).toContain("Retry-After");
    expect(endpoints.find((e) => e.id === "token-create")?.description).toMatch(/409.*422/);
  });

  test("admin-only addresses are the ones the memory service guards", () => {
    expect(endpoints.filter((e) => e.adminOnly).map((e) => `${e.method} ${e.path}`)).toEqual([
      "GET /memory/api/memory/cards",
      "POST /memory/api/memory/cards/{id}/{decision}",
      "POST /memory/api/memory/episodes/{id}/redact",
    ]);
  });
});

describe("buildLlmsTxt", () => {
  const text = buildLlmsTxt(ORIGIN);

  test("starts like an llms.txt and names the base URL", () => {
    expect(text.startsWith("# folio\n> ")).toBe(true);
    expect(text).toContain(memoryBaseUrl(ORIGIN));
  });

  test("mentions every endpoint", () => {
    for (const ep of endpoints) expect(text).toContain(`### ${ep.method} ${ep.path}`);
  });

  test("tells an agent to say its name, and shows no curl for what a token cannot call", () => {
    expect(text).toContain("X-Agent-Id");
    expect(text).toContain("X-Agent-Tool");
    expect(text).not.toContain(`curl -X POST ${ORIGIN}/api/`);
  });

  test("only ever holds the token placeholder, and no address but the given site", () => {
    expect(text).toContain("<토큰>");
    expect(text).not.toMatch(/folio_[A-Za-z0-9]{8,}/);
    expect(text).not.toMatch(/\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b/);
    const hosts = new Set([...text.matchAll(/https?:\/\/([^/\s"'`]+)/g)].map((m) => m[1]));
    expect([...hosts]).toEqual([new URL(ORIGIN).host]);
    expect(buildLlmsTxt("https://other.example.org")).not.toContain(ORIGIN);
  });
});
