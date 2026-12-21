"use client";

import { useSyncExternalStore } from "react";

const noSubscribe = () => () => {};

/**
 * False on the server and while React hydrates, true after. Screens under a Suspense
 * boundary hydrate late, when the query cache may already hold data the server render
 * did not have (the shell fetched it); gating that data on this keeps both renders equal.
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(noSubscribe, () => true, () => false);
}
