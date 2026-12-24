"use client";

import { useQuery } from "@tanstack/react-query";

import { apiFetch, json } from "./client";
import type { ServerSchemas } from "./schemas";

/** The server's own rule (`auth/passwords.py`); it checks again. */
export const PASSWORD_MIN = 12;

export type LoginMethods = ServerSchemas["LoginMethods"];
export type Account = ServerSchemas["AccountOut"];

export const loginMethodsKey = ["login-methods"] as const;

/** Which sign-in this server has: Google, or a name and a password when it has no Google keys. */
export function useLoginMethods() {
  return useQuery({
    queryKey: loginMethodsKey,
    queryFn: ({ signal }) => apiFetch<LoginMethods>("/api/auth/methods", { signal }),
    staleTime: 5 * 60_000,
  });
}

export function passwordLogin(handle: string, password: string) {
  return apiFetch<void>("/api/auth/password/login", json("POST", { handle, password }));
}

/** Makes the first account of a fresh server, its master, and signs in. */
export function setUpMaster(code: string, handle: string, password: string) {
  return apiFetch<void>("/api/auth/setup", json("POST", { code, handle, password }));
}

export function changePassword(current: string, next: string) {
  return apiFetch<void>("/api/auth/password", json("POST", { current, new: next }));
}
