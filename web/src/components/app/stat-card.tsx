import type { LucideIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * One number of a dashboard: what it is, the number, and a line under it. With `href` the whole
 * card is a door to its screen; a link inside `note` still goes its own way.
 */
export function StatCard({
  icon: Icon,
  picture,
  label,
  value,
  unit,
  note,
  href,
  isBad = false,
  children,
}: {
  icon?: LucideIcon;
  /** A pixel picture at the top right, in place of the icon. */
  picture?: ReactNode;
  label: string;
  /** null: not known yet. */
  value: string | null;
  unit?: string;
  note?: ReactNode;
  href?: string;
  /** Something here needs a look. */
  isBad?: boolean;
  /** A small picture of the number, between it and the note. */
  children?: ReactNode;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="relative min-w-0 rounded-lg border border-line bg-surface px-4 py-3 has-[a:hover]:border-line-strong"
    >
      {picture ? <span className="absolute top-3 right-4">{picture}</span> : null}
      <p className="flex items-center gap-1.5 text-[13px] text-fg-muted">
        {Icon ? <Icon aria-hidden className={cn("size-3.5 shrink-0", isBad ? "text-danger" : "text-brand")} /> : null}
        {href ? (
          <Link
            href={href}
            className="truncate outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:ring-2 focus-visible:after:ring-fg"
          >
            {label}
          </Link>
        ) : (
          <span className="truncate">{label}</span>
        )}
      </p>
      <p className={cn("mt-1 truncate font-pixel text-2xl leading-8 font-bold tabular-nums", isBad && "text-danger")}>
        {value ?? "-"}
        {unit ? <span className="ml-1 font-sans text-[13px] font-medium text-fg-muted">{unit}</span> : null}
      </p>
      {children}
      {/* The line is kept while the note loads, so nothing jumps. */}
      <p className="min-h-[18px] truncate text-[12px] text-fg-muted [&_a]:relative [&_a]:z-10">{note}</p>
    </div>
  );
}
