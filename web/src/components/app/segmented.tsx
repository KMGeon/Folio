"use client";

import type { ReactNode } from "react";

import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { cn } from "@/lib/utils";

/** A few choices side by side, one always picked: the span of a chart, the way a screen is drawn. */
export function Segmented<V extends string>({
  label,
  value,
  onChange,
  options,
  size = "sm",
}: {
  label: string;
  value: V;
  onChange: (value: V) => void;
  options: readonly { value: V; label: string; icon?: ReactNode }[];
  size?: "sm" | "default";
}) {
  return (
    <ToggleGroup
      type="single"
      role="radiogroup"
      aria-label={label}
      value={value}
      // Pressing the picked one again would leave nothing picked.
      onValueChange={(next) => next && onChange(next as V)}
      spacing={0}
      className="max-w-full overflow-x-auto rounded-md bg-raised p-0.5"
    >
      {options.map((o) => (
        <ToggleGroupItem
          key={o.value}
          value={o.value}
          className={cn(
            "cursor-pointer gap-1.5 rounded-sm! text-fg-muted data-[state=on]:bg-brand-muted data-[state=on]:font-semibold data-[state=on]:text-brand",
            size === "sm" ? "h-6 px-2.5! text-xs" : "h-7 px-3!",
          )}
        >
          {o.icon}
          {o.label}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
