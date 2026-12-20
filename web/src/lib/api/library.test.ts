import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { beforeEach, describe, expect, test, vi } from "vitest";

const calls = vi.hoisted(() => ({ apiFetch: vi.fn() }));

vi.mock("./client", async (orig) => ({
  ...(await orig<typeof import("./client")>()),
  apiFetch: calls.apiFetch,
}));

import { ApiError } from "./client";
import { libraryCountsKey, libraryDocKey, libraryQueryKey, useLibraryDoc } from "./library";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return createElement(QueryClientProvider, { client }, children);
}

beforeEach(() => {
  calls.apiFetch.mockReset();
});

describe("library cache keys", () => {
  test("no doc id can share the counts' place in the cache", () => {
    expect(libraryDocKey("counts")).not.toEqual(libraryCountsKey);
  });

  test("every library key sits under the list key, so one refresh after a save reaches all of them", () => {
    for (const key of [libraryDocKey("x"), libraryCountsKey]) {
      expect(key.slice(0, libraryQueryKey.length)).toEqual([...libraryQueryKey]);
    }
  });
});

describe("useLibraryDoc", () => {
  test("an address that is no doc id (/skills/counts) is not found, and nothing is asked of the server", async () => {
    const { result } = renderHook(() => useLibraryDoc("counts"), { wrapper });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toBeInstanceOf(ApiError);
    expect((result.current.error as ApiError).status).toBe(404);
    expect((result.current.error as ApiError).detail).toBe("글을 찾을 수 없습니다");
    expect(calls.apiFetch).not.toHaveBeenCalled();
  });

  test("a doc id is read from the server", async () => {
    const id = "00000000-0000-4000-9000-000000000001";
    calls.apiFetch.mockResolvedValue({ id, kind: "book" });
    const { result } = renderHook(() => useLibraryDoc(id), { wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(calls.apiFetch).toHaveBeenCalledWith(`/api/library/${id}`);
  });
});
