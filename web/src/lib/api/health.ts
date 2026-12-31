"use client";

import { useQuery } from "@tanstack/react-query";

import { apiFetch, isSignedOut } from "./client";

const HEALTH_POLL_MS = 30_000;

/** Whether this very server answers right now, asked from the visitor's browser. No sign-in needed. */
export function useServerHealth() {
  return useQuery({
    queryKey: ["status", "server"] as const,
    queryFn: () => apiFetch<{ version: string }>("/api/health"),
    refetchInterval: HEALTH_POLL_MS,
    retry: false,
  });
}

/** Whether the memory engine behind the server answers. It only answers signed-in visitors. */
export function useMemoryHealth() {
  return useQuery({
    queryKey: ["status", "memory"] as const,
    queryFn: () => apiFetch<{ ok: boolean }>("/memory/health"),
    // Signed out stays signed out: no need to keep asking.
    refetchInterval: (query) => (isSignedOut(query.state.error) ? false : HEALTH_POLL_MS),
    retry: false,
  });
}
