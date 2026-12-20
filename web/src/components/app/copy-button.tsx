"use client";

import { Button } from "@astryxdesign/core/Button";
import { Check, Copy } from "lucide-react";
import { useState } from "react";

type Status = "idle" | "done" | "failed";

/**
 * Copies `text` with the clipboard API. When that is missing or refused, it says so
 * and calls `onFail` so the caller can select the text for hand copying.
 */
export function CopyButton({
  text,
  label = "복사",
  onFail,
}: {
  text: string;
  label?: string;
  onFail?: () => void;
}) {
  const [status, setStatus] = useState<Status>("idle");

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setStatus("done");
    } catch {
      setStatus("failed");
      onFail?.();
    }
  };

  return (
    <span className="inline-flex items-center gap-2">
      <Button
        label={label}
        size="sm"
        icon={status === "done" ? <Check aria-hidden /> : <Copy aria-hidden />}
        onClick={() => void copy()}
      />
      <span role="status" aria-live="polite" className="text-xs text-fg-muted">
        {status === "done" ? "복사했습니다" : null}
        {status === "failed" ? "복사하지 못했습니다. 글자를 직접 선택해 복사하세요" : null}
      </span>
    </span>
  );
}
