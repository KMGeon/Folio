"use client";

import { useQuery } from "@tanstack/react-query";

import { useHydrated } from "@/lib/use-hydrated";

import { apiFetch, isSignedOut } from "./client";
import type { ServerSchemas } from "./schemas";

/** `GET /api/me`: the account behind the session cookie. */
export type Me = ServerSchemas["Me"];

export const meQueryKey = ["me"] as const;

/**
 * The signed-in account (`GET /api/me`), with loading and error state.
 * A 401 is not retried: it means there is no session, and the shell shows the sign-in screen.
 */
export function useMeQuery() {
  return useQuery({
    queryKey: meQueryKey,
    queryFn: ({ signal }) => apiFetch<Me>("/api/me", { signal }),
    staleTime: 5 * 60_000,
    retry: (count, error) => !isSignedOut(error) && count < 1,
  });
}

/** The signed-in account, or undefined until it has loaded and the screen has hydrated. */
export function useMe(): Me | undefined {
  const data = useMeQuery().data;
  return useHydrated() ? data : undefined;
}

/** Ends the session on the server (`POST /api/auth/logout`); the server expires the cookie. */
export function logout(): Promise<void> {
  return apiFetch<void>("/api/auth/logout", { method: "POST" });
}
