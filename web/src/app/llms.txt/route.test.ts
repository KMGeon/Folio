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
});
