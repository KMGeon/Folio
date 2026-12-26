"use client";

import { Share2 } from "lucide-react";
import { useState } from "react";

import type { SendText } from "@/lib/i18n/landing";

/** Nobody starts a server from a phone: hands the quickstart to the phone's own share sheet, or copies its address. */
export function SendLink({ text }: { text: SendText }) {
  const [status, setStatus] = useState<"idle" | "copied" | "failed">("idle");
  const send = async () => {
    const url = `${window.location.origin}/docs/quickstart`;
    try {
      if (navigator.share) {
        await navigator.share({ title: "folio", url });
        return;
      }
      await navigator.clipboard.writeText(url);
      setStatus("copied");
    } catch (error) {
      // Closing the share sheet is not a failure.
      if (!(error instanceof DOMException && error.name === "AbortError")) setStatus("failed");
    }
  };
  return (
    <div className="bg-[#12343a] p-4 shadow-[inset_0_0_0_2px_#35624f]">
      <p>{text.why}</p>
      <button
        type="button"
        onClick={() => void send()}
        className="pixel-focus mt-3 flex min-h-12 w-full cursor-pointer items-center justify-center gap-2.5 bg-paper px-4 font-pixel text-[18px] font-bold text-ink"
      >
        <Share2 aria-hidden className="size-4" />
        {text.send}
      </button>
      <p role="status" className="mt-2 empty:hidden">
        {status === "idle" ? "" : text[status]}
      </p>
    </div>
  );
}
