import { describe, expect, test, vi } from "vitest";

vi.mock("next/server", () => ({ connection: async () => {} }));

import { buildLlmsTxt } from "@/lib/api-docs";

import { GET } from "./route";

describe("GET /llms.txt", () => {
  test("serves the guide as private plain text", async () => {
    const res = await GET(new Request("https://folio.example.com/llms.txt"));
    expect(res.headers.get("content-type")).toBe("text/plain; charset=utf-8");
    expect(res.headers.get("cache-control")).toBe("private, no-store");
    expect(await res.text()).toBe(buildLlmsTxt("https://folio.example.com"));
  });

  test("names the visitor's address, not the container's, behind the proxy", async () => {
    const headers = { host: "folio.example.com", "x-forwarded-proto": "https" };
    const res = await GET(new Request("http://0.0.0.0:3000/llms.txt", { headers }));
    expect(await res.text()).toBe(buildLlmsTxt("https://folio.example.com"));
    const lan = await GET(new Request("http://0.0.0.0:3000/llms.txt", { headers: { host: "192.0.2.5:8080" } }));
    expect(await lan.text()).toBe(buildLlmsTxt("http://192.0.2.5:8080"));
  });
});
