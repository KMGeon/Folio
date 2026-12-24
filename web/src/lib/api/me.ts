"use client";

import { useQuery } from "@tanstack/react-query";

import { DEFAULT_TIMEZONE, setTimeZone } from "@/lib/time-zone";
import { useHydrated } from "@/lib/use-hydrated";

import { apiFetch, isSignedOut } from "./client";
import type { ServerSchemas } from "./schemas";

/** `GET /api/me`: the account behind the session cookie. */
export type Me = ServerSchemas["Me"];

export type Site = Me["site"];

/** Until the account has loaded. The time zone is the server's own default, so nothing jumps on most servers. */
const DEFAULT_SITE: Site = { owner_name: "사용자님", human_desk: null, timezone: DEFAULT_TIMEZONE };

export const meQueryKey = ["me"] as const;

/**
 * The signed-in account (`GET /api/me`), with loading and error state.
 * A 401 is not retried: it means there is no session, and the shell shows the sign-in screen.
 */
export function useMeQuery() {
  return useQuery({
    queryKey: meQueryKey,
    queryFn: async ({ signal }) => {
      const me = await apiFetch<Me>("/api/me", { signal });
      // A deploy moves the server and the web one after the other; an older server has no `site` yet.
      if (me.site) setTimeZone(me.site.timezone);
      return me;
    },
    staleTime: 5 * 60_000,
    retry: (count, error) => !isSignedOut(error) && count < 1,
  });
}

/** The signed-in account, or undefined until it has loaded and the screen has hydrated. */
export function useMe(): Me | undefined {
  const data = useMeQuery().data;
  return useHydrated() ? data : undefined;
}

/** How this server speaks of its owner, and its clock. */
export function useSite(): Site {
  return useMe()?.site ?? DEFAULT_SITE;
}

/** Ends the session on the server (`POST /api/auth/logout`); the server expires the cookie. */
export function logout(): Promise<void> {
  return apiFetch<void>("/api/auth/logout", { method: "POST" });
}
