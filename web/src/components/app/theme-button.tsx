"use client";

import { Moon, Sun } from "lucide-react";

import { setThemeMode, useThemeMode } from "@/lib/theme-mode";

/** Switches between the dark and the light screen; this browser keeps the choice. */
export function ThemeButton() {
  const next = useThemeMode() === "dark" ? "light" : "dark";
  const label = next === "light" ? "밝은 화면으로" : "어두운 화면으로";
  const Icon = next === "light" ? Sun : Moon;
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={() => setThemeMode(next)}
      className="inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-md text-fg-muted outline-none transition-colors hover:bg-raised hover:text-fg focus-visible:ring-2 focus-visible:ring-fg"
    >
      <Icon aria-hidden className="size-4" />
    </button>
  );
}
