import { describe, expect, test } from "vitest";

import { authRedirect, googleStartPath, safeNextPath } from "./auth-routes";

describe("safeNextPath", () => {
  test("keeps a same-site path with its query", () => {
    expect(safeNextPath("/memories?q=%ED%95%9C%EA%B8%80")).toBe("/memories?q=%ED%95%9C%EA%B8%80");
    expect(safeNextPath("/memories")).toBe("/memories");
  });

  test("falls back to the home screen for missing, foreign or server targets", () => {
    for (const raw of [
      null,
      "",
      "memories",
      "https://evil.example/x",
      "//evil.example/x",
      "/\\evil.example",
      "javascript:alert(1)",
      "/login",
      "/login?next=%2Fmemories",
      "/api/auth/logout",
      "/memory/episodes",
    ]) {
      expect(safeNextPath(raw)).toBe("/home");
    }
  });
});

describe("googleStartPath", () => {
  test("points at the server with a checked next", () => {
    expect(googleStartPath("/tokens?a=1")).toBe("/api/auth/google/start?next=%2Ftokens%3Fa%3D1");
    expect(googleStartPath("https://evil.example")).toBe("/api/auth/google/start?next=%2Fhome");
  });
});

describe("authRedirect", () => {
  test("sends visitors without a session cookie to login with next", () => {
    expect(authRedirect("/memories", "", false)).toBe("/login?next=%2Fmemories");
    expect(authRedirect("/settings", "?tab=1", false)).toBe("/login?next=%2Fsettings%3Ftab%3D1");
  });

  test("lets anyone see the intro and login pages", () => {
    expect(authRedirect("/", "", false)).toBeNull();
    expect(authRedirect("/login", "?next=%2Ftokens", false)).toBeNull();
  });

  test("lets anyone read the public site, and only that", () => {
    for (const path of ["/docs", "/docs/mcp", "/docs/assets/memory-layers.png", "/use-cases/coding", "/pricing", "/status"]) {
      expect(authRedirect(path, "", false)).toBeNull();
      expect(authRedirect(path, "", true)).toBeNull();
    }
    expect(authRedirect("/docsx", "", false)).toBe("/login?next=%2Fdocsx");
    expect(authRedirect("/api-docs", "", false)).toBe("/login?next=%2Fapi-docs");
  });

  test("sends visitors with a cookie from the main page to the home screen", () => {
    expect(authRedirect("/", "?ref=x", true)).toBe("/home");
  });

  test("never bounces /login with a cookie: an expired cookie would loop", () => {
    expect(authRedirect("/login", "", true)).toBeNull();
  });

  test("lets visitors with a cookie through private pages", () => {
    expect(authRedirect("/memories", "", true)).toBeNull();
  });
});
