"use client";

import { useId } from "react";

import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export type SelectOption = { value: string; label: string; disabled?: boolean };

/** The list cannot hold an empty value (it means "nothing picked"), so "all of them" travels under this name. */
const ALL = "\u0000all";

/**
 * The one drop-down of the app. An option whose value is "" stands for "all" and can be picked like
 * the others; without such an option, "" shows the placeholder.
 */
export function SelectField({
  label,
  hideLabel = false,
  value,
  options,
  onChange,
  placeholder = "고르세요",
  disabled,
  size,
  className,
}: {
  label: string;
  /** The label is then read out only. */
  hideLabel?: boolean;
  value: string;
  options: readonly SelectOption[];
  onChange: (value: string) => void;
  placeholder?: string;
  disabled?: boolean;
  size?: "sm" | "default";
  /** On the button: its width. */
  className?: string;
}) {
  const id = useId();
  const hasAll = options.some((o) => o.value === "");
  const select = (
    <Select value={value === "" && hasAll ? ALL : value} onValueChange={(v) => onChange(v === ALL ? "" : v)} disabled={disabled}>
      <SelectTrigger id={id} size={size} aria-label={hideLabel ? label : undefined} className={cn("min-w-0 [&>span]:truncate", className)}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {options.map((o) => (
          <SelectItem key={o.value} value={o.value === "" ? ALL : o.value} disabled={o.disabled}>
            {o.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
  if (hideLabel) return select;
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      {select}
    </div>
  );
}
