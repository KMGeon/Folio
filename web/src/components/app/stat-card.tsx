import type { LucideIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

/**
 * One number of a dashboard: what it is, the number, and a line under it. With `href` the whole
 * card is a door to its screen; a link inside `note` still goes its own way.
 */
export function StatCard({
  icon: Icon,
  label,
  value,
  unit,
  note,
  href,
}: {
  icon: LucideIcon;
  label: string;
  /** null: not known yet. */
  value: string | null;
  unit: string;
  note?: ReactNode;
  href?: string;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="relative min-w-0 rounded-lg border border-line bg-surface px-3.5 py-3 has-[a:hover]:border-line-strong"
    >
      <p className="flex items-center gap-1.5 text-[13px] text-fg-muted">
        <Icon aria-hidden className="size-3.5 shrink-0 text-brand" />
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
      <p className="mt-1 text-2xl leading-8 font-bold tabular-nums">
        {value ?? "-"}
        <span className="ml-0.5 text-[13px] font-medium text-fg-muted">{unit}</span>
      </p>
      {/* The line is kept while the note loads, so nothing jumps. */}
      <p className="min-h-[18px] truncate text-[12px] text-fg-muted [&_a]:relative [&_a]:z-10">{note}</p>
    </div>
  );
}
