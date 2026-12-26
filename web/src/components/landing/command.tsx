"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";

import type { CommandText } from "@/lib/i18n/landing";

/**
 * A command and the button that copies it. On a phone the lines wrap, so all of it can be read;
 * wider, a line that is too long scrolls sideways (focusable, so the arrow keys can scroll it).
 */
export function Command({ label, text, children }: { label: string; text: CommandText; children: string }) {
  const [status, setStatus] = useState<"idle" | "copied" | "failed">("idle");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(children);
      setStatus("copied");
    } catch {
      setStatus("failed");
    }
  };
  const Icon = status === "copied" ? Check : Copy;
  return (
    <div className="bg-[#0b1f24]">
      <div className="flex min-h-11 items-center justify-between border-b-2 border-[#12343a] pl-4 text-[#c5d6cb] md:pl-5">
        <span>{text.terminal}</span>
        <button
          type="button"
          aria-label={`${text.copy}: ${label}`}
          onClick={() => void copy()}
          className="pixel-focus flex min-h-11 cursor-pointer items-center gap-2 px-4 text-paper hover:bg-moss"
        >
          <Icon aria-hidden className="size-4" />
          <span role="status">{status === "idle" ? text.copy : text[status]}</span>
        </button>
      </div>
      <pre
        tabIndex={0}
        role="region"
        aria-label={label}
        className="pixel-focus overflow-x-auto px-4 py-4 font-mono text-[12px] leading-5 text-[#d8ecc8] max-md:wrap-anywhere max-md:whitespace-pre-wrap md:px-5"
      >
        {children}
      </pre>
    </div>
  );
}
