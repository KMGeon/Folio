import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { ApiError, apiFetch, buildQuery, isSignedOut, pathSegment } from "./client";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

function sent(call = 0): RequestInit {
  return fetchMock.mock.calls[call][1] ?? {};
}

describe("apiFetch", () => {
  test("sends the session cookie, no bearer token, and parses json", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, { handle: "owner", role: "admin" }));

    const me = await apiFetch<{ handle: string }>("/api/me");

    expect(me).toEqual({ handle: "owner", role: "admin" });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/me");
    expect(sent().credentials).toBe("include");
    const headers = new Headers(sent().headers);
    expect(headers.has("Authorization")).toBe(false);
    expect(headers.has("Content-Type")).toBe(false);
  });

  test("sends an encoded confirm header", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, {}));
    await apiFetch("/api/tokens/1", { method: "DELETE", confirm: "모든 기억 삭제" });
    expect(new Headers(sent().headers).get("X-Folio-Confirm")).toBe(
      "%EB%AA%A8%EB%93%A0%20%EA%B8%B0%EC%96%B5%20%EC%82%AD%EC%A0%9C",
    );
  });

  test("sets a json content type when a body is sent", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, { id: "1" }));
    await apiFetch("/memory/recall", { method: "POST", body: JSON.stringify({ query: "배포" }) });
    expect(new Headers(sent().headers).get("Content-Type")).toBe("application/json");
    expect(sent().body).toBe('{"query":"배포"}');
  });

  test("throws ApiError with the server's detail", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(403, { detail: "관리자만 사용할 수 있습니다" }));
    await expect(apiFetch("/memory/cards")).rejects.toMatchObject({ status: 403, detail: "관리자만 사용할 수 있습니다" });
  });

  test("a 401 is an ApiError the shell reads as signed out; nothing redirects", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    fetchMock.mockResolvedValueOnce(jsonResponse(401, { detail: "로그인이 필요합니다" }));
    const error = await apiFetch("/api/me").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(isSignedOut(error)).toBe(true);
    expect(assign).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  test("a refused body (422): the server's own words are shown, the framework's are not", async () => {
    const problem = (type: string, msg: string) => ({ type, loc: ["body", "name"], msg });
    fetchMock.mockResolvedValueOnce(jsonResponse(422, { detail: [problem("missing", "Field required"), problem("value_error", "Value error, 내용을 적어 주세요")] }));
    await expect(apiFetch("/api/x")).rejects.toMatchObject({ status: 422, detail: "내용을 적어 주세요" });
    fetchMock.mockResolvedValueOnce(jsonResponse(422, { detail: [problem("missing", "Field required")] }));
    await expect(apiFetch("/api/x")).rejects.toMatchObject({ status: 422, detail: "요청을 처리하지 못했습니다" });
  });

  test("falls back to a generic detail when the body has none", async () => {
    fetchMock.mockResolvedValueOnce(new Response("<html>", { status: 502 }));
    await expect(apiFetch("/api/me")).rejects.toMatchObject({ status: 502, detail: "요청을 처리하지 못했습니다" });
  });

  test("a network failure is status 0", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(apiFetch("/api/me")).rejects.toMatchObject({ status: 0 });
  });

  test("an abort is passed through", async () => {
    fetchMock.mockRejectedValueOnce(new DOMException("aborted", "AbortError"));
    await expect(apiFetch("/api/me")).rejects.toMatchObject({ name: "AbortError" });
  });

  test("204 and empty bodies are undefined", async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(apiFetch("/api/auth/logout", { method: "POST" })).resolves.toBeUndefined();
    fetchMock.mockResolvedValueOnce(new Response("", { status: 200 }));
    await expect(apiFetch("/api/x")).resolves.toBeUndefined();
  });

  test("an unreadable 200 body is an error", async () => {
    fetchMock.mockResolvedValueOnce(new Response("not json", { status: 200 }));
    await expect(apiFetch("/api/x")).rejects.toBeInstanceOf(ApiError);
  });
});

describe("isSignedOut", () => {
  test("only a 401 ApiError", () => {
    expect(isSignedOut(new ApiError(401, "x"))).toBe(true);
    expect(isSignedOut(new ApiError(403, "x"))).toBe(false);
    expect(isSignedOut(new Error("x"))).toBe(false);
  });
});

describe("buildQuery", () => {
  test("drops empty values and keeps false and 0", () => {
    expect(buildQuery({})).toBe("");
    expect(buildQuery({ a: null, b: undefined, c: "" })).toBe("");
    expect(buildQuery({ a: "b", c: null, e: 3, f: false, g: 0 })).toBe("?a=b&e=3&f=false&g=0");
    expect(buildQuery({ "a&b": "c=d" })).toBe("?a%26b=c%3Dd");
  });
});

describe("pathSegment", () => {
  test("encodes and refuses path characters", () => {
    expect(pathSegment("업무")).toBe("%EC%97%85%EB%AC%B4");
    for (const v of ["a/b", "a#b", "a?b", "a\\b"]) expect(() => pathSegment(v)).toThrow();
  });
});
