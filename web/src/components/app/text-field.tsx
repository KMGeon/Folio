"use client";

import type { LucideIcon } from "lucide-react";
import { useId, type ComponentProps, type ReactNode } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

type FieldProps = {
  label: string;
  /** The label is then read out only. */
  hideLabel?: boolean;
  description?: string;
  /** What is wrong with the value; takes the description's place. */
  error?: string;
};

/** A label over its control, and one line under it: what to type, or what is wrong. */
function Field({ id, label, hideLabel, description, error, children }: FieldProps & { id: string; children: ReactNode }) {
  const note = error ?? description;
  return (
    <div className="flex w-full min-w-0 flex-col gap-1.5">
      <Label htmlFor={id} className={hideLabel ? "sr-only" : undefined}>
        {label}
      </Label>
      {children}
      {note ? (
        <p id={`${id}-note`} className={cn("text-xs", error ? "text-danger" : "text-fg-muted")}>
          {note}
        </p>
      ) : null}
    </div>
  );
}

const noteId = (id: string, { description, error }: FieldProps) => (error || description ? `${id}-note` : undefined);

export function TextField({
  label,
  hideLabel,
  description,
  error,
  icon: Icon,
  onChange,
  className,
  ...input
}: FieldProps &
  Omit<ComponentProps<typeof Input>, "onChange"> & {
    /** Sits inside the box, before the text. */
    icon?: LucideIcon;
    onChange: (value: string) => void;
  }) {
  const id = useId();
  const field = { label, hideLabel, description, error };
  return (
    <Field id={id} {...field}>
      <div className="relative">
        {Icon ? <Icon aria-hidden className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-fg-faint" /> : null}
        <Input
          id={id}
          aria-invalid={error ? true : undefined}
          aria-describedby={noteId(id, field)}
          onChange={(e) => onChange(e.target.value)}
          className={cn(Icon && "pl-8", className)}
          {...input}
        />
      </div>
    </Field>
  );
}

export function TextAreaField({
  label,
  hideLabel,
  description,
  error,
  onChange,
  ...area
}: FieldProps & Omit<ComponentProps<typeof Textarea>, "onChange"> & { onChange: (value: string) => void }) {
  const id = useId();
  const field = { label, hideLabel, description, error };
  return (
    <Field id={id} {...field}>
      <Textarea
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={noteId(id, field)}
        onChange={(e) => onChange(e.target.value)}
        {...area}
      />
    </Field>
  );
}
