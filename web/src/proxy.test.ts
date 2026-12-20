import { NextRequest } from "next/server";
import { describe, expect, test } from "vitest";

import { config, proxy } from "./proxy";

const re = new RegExp(`^${config.matcher[0]}$`);
const protectedPath = (p: string) => re.test(p);

describe("proxy matcher", () => {
  test("protects pages, including ones whose last segment has a dot", () => {
    expect(protectedPath("/memories")).toBe(true);
    expect(protectedPath("/pages/topic/node.js")).toBe(true);
    expect(protectedPath("/data.json")).toBe(true);
    expect(protectedPath("/llms.txt")).toBe(true);
    expect(protectedPath("/api-docs")).toBe(true);
  });

  test("skips the server's /api and /memory, Next internals and real asset files", () => {
    expect(protectedPath("/api/me")).toBe(false);
    expect(protectedPath("/memory/episodes")).toBe(false);
    expect(protectedPath("/memory")).toBe(false);
    expect(protectedPath("/_next/static/x.js")).toBe(false);
    for (const f of ["a.svg", "a.png", "favicon.ico", "a.css", "a.js", "robots.txt", "a.woff2"]) {
      expect(protectedPath(`/${f}`)).toBe(false);
    }
  });
});

describe("proxy", () => {
  const req = (path: string, cookie?: string) =>
    new NextRequest(new URL(path, "https://folio.test"), cookie ? { headers: { cookie } } : undefined);

  test("redirects to login without the session cookie", () => {
    const res = proxy(req("/memories?q=a"));
    expect(res.headers.get("location")).toBe("https://folio.test/login?next=%2Fmemories%3Fq%3Da");
  });

  test("lets the request through with the cookie", () => {
    const res = proxy(req("/memories", "folio_session=abc"));
    expect(res.headers.get("location")).toBeNull();
  });

  test("sends the main page on to home with the cookie", () => {
    expect(proxy(req("/", "folio_session=abc")).headers.get("location")).toBe("https://folio.test/home");
  });
});
