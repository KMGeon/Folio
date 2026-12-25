"use client";

import type { ReactNode } from "react";

import { Toggle } from "@/components/ui/toggle";
import { formatNumber } from "@/lib/format";

/** A filter that is on or off, with how many it would leave. */
export function FilterChip({
  label,
  icon,
  count,
  active,
  onClick,
}: {
  label: string;
  icon?: ReactNode;
  count?: number;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <Toggle
      variant="outline"
      size="sm"
      pressed={active}
      onPressedChange={onClick}
      className="cursor-pointer gap-1.5 border-line font-normal text-fg-muted aria-pressed:border-brand aria-pressed:text-fg"
    >
      {icon}
      {label}
      {count == null ? null : <span className="text-fg-faint tabular-nums">{formatNumber(count)}</span>}
    </Toggle>
  );
}
