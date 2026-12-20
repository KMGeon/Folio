"use client";

import { useSyncExternalStore } from "react";

const noSubscribe = () => () => {};

/**
 * This site's own origin (`https://<domain>`), read in the browser. The same image runs
 * on any domain, so addresses shown to people are built from where the page was opened,
 * never from a literal. Null during server rendering, before hydration.
 */
export function useSiteOrigin(): string | null {
  return useSyncExternalStore(noSubscribe, () => window.location.origin, () => null);
}
