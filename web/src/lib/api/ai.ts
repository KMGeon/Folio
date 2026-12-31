"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch, json } from "./client";
import type { components } from "./memory-schema.gen";

const BASE = "/memory/api/memory/ai";
const key = ["ai-settings"] as const;

type Schemas = components["schemas"];
export type AiSettings = Schemas["AiOut"];
export type AiProvider = Schemas["ProviderOut"];
export type ProviderId = AiProvider["id"];
export type AiModels = Schemas["ModelsOut"];
/** What a company last answered with this key. */
export type AiAnswer = Schemas["StatusOut"]["state"];

/** Which AI companies, keys and models this server uses. While the search index is being rebuilt it asks again. */
export function useAiSettings() {
  return useQuery({
    queryKey: key,
    queryFn: ({ signal }) => apiFetch<AiSettings>(BASE, { signal }),
    refetchInterval: (query) => (query.state.data?.switching ? 3000 : false),
  });
}

/** The models the saved key can use, from the company itself. Asked only once a company with a key is chosen. */
export function useAiModels(provider: ProviderId | "", enabled: boolean) {
  return useQuery({
    queryKey: ["ai-models", provider],
    queryFn: ({ signal }) => apiFetch<AiModels>(`${BASE}/models/${provider}`, { signal }),
    enabled: enabled && provider !== "",
    staleTime: 10 * 60_000,
    retry: false,
  });
}

/** Every change answers with the settings as they are now. */
export function useSaveAi<V>(send: (value: V) => Promise<AiSettings>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: (now) => {
      client.setQueryData(key, now);
      void client.invalidateQueries({ queryKey: ["ai-models"] });
    },
  });
}

export const saveKey = (v: { provider: ProviderId; key: string }) =>
  apiFetch<AiSettings>(`${BASE}/keys/${v.provider}`, json("PUT", { key: v.key }));
export const deleteKey = (provider: ProviderId) => apiFetch<AiSettings>(`${BASE}/keys/${provider}`, { method: "DELETE" });
/** Asks every company with a key for the cheapest answer there is, and says what each answered. */
export const checkKeys = () => apiFetch<AiSettings>(`${BASE}/check`, { method: "POST" });
/** One company and the keys it still lacks: the server picks the models and saves all of it or nothing. */
export const saveSetup = (v: Schemas["SetupIn"]) => apiFetch<AiSettings>(`${BASE}/setup`, json("PUT", v));
export const saveLlm = (v: Schemas["LlmIn"]) => apiFetch<AiSettings>(`${BASE}/llm`, json("PUT", v));
export const saveEmbed = (v: Schemas["EmbedIn"]) => apiFetch<AiSettings>(`${BASE}/embed`, json("PUT", v));
