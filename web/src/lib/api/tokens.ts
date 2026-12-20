"use client";

import { useQuery } from "@tanstack/react-query";

import { apiFetch, json, pathSegment } from "./client";
import type { ApiTokenInfo, CreatedToken, TokenScope } from "./types";

export const tokensQueryKey = ["tokens"] as const;

export function useTokens() {
  return useQuery({
    queryKey: tokensQueryKey,
    queryFn: ({ signal }) => apiFetch<ApiTokenInfo[]>("/api/tokens", { signal }),
  });
}

export function createToken(name: string, agent: string | null, scopes?: TokenScope[]) {
  return apiFetch<CreatedToken>("/api/tokens", json("POST", { name, agent, scopes }));
}

export function revokeToken(id: string) {
  return apiFetch<void>(`/api/tokens/${pathSegment(id)}`, { method: "DELETE" });
}
