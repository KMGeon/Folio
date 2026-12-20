import { QueryClient } from "@tanstack/react-query";
import { describe, expect, test, vi } from "vitest";

import { ApiError } from "@/lib/api/client";

import { onSignedOut } from "./providers";

describe("onSignedOut", () => {
  function setup() {
    const client = new QueryClient();
    const invalidate = vi.spyOn(client, "invalidateQueries").mockResolvedValue(undefined);
    return { handle: onSignedOut(() => client), invalidate };
  }

  test("a 401 anywhere asks /api/me again, so the shell can show the sign-in panel", () => {
    const { handle, invalidate } = setup();
    handle(new ApiError(401, "x"), { queryKey: ["memory", "stats"] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["me"], exact: true });
  });

  test("a 401 from /api/me itself does not ask again (no loop)", () => {
    const { handle, invalidate } = setup();
    handle(new ApiError(401, "x"), { queryKey: ["me"] });
    expect(invalidate).not.toHaveBeenCalled();
  });

  test("other errors are left alone", () => {
    const { handle, invalidate } = setup();
    handle(new ApiError(403, "x"), { queryKey: ["memory", "cards", "pending"] });
    handle(new Error("x"));
    expect(invalidate).not.toHaveBeenCalled();
  });
});
