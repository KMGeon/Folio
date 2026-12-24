"use client";

import { useSyncExternalStore } from "react";

import { THEME_KEY } from "./theme-script";

/** Dark is the default; light is a choice kept in this browser. */
export type ThemeMode = "dark" | "light";

const listeners = new Set<() => void>();
/** The choice made on this page, for browsers that keep nothing (private windows). */
let picked: ThemeMode | null = null;

function read(): ThemeMode {
  if (picked) return picked;
  try {
    return localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

export function setThemeMode(mode: ThemeMode): void {
  picked = mode;
  try {
    localStorage.setItem(THEME_KEY, mode);
  } catch {
    // Nothing is kept: the choice lasts until the page is reloaded.
  }
  listeners.forEach((tell) => tell());
}

function subscribe(tell: () => void): () => void {
  // Another tab changed it.
  const onStorage = (event: StorageEvent) => {
    if (event.key !== THEME_KEY) return;
    picked = null;
    tell();
  };
  listeners.add(tell);
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(tell);
    window.removeEventListener("storage", onStorage);
  };
}

/** The mode in use; the server and the first client render always say dark. */
export function useThemeMode(): ThemeMode {
  return useSyncExternalStore(subscribe, read, () => "dark");
}
