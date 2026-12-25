"use client";

import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api/client";

import { Modal } from "./modal";
import { errorMessage } from "./states";
import { TextField } from "./text-field";

type ConfirmDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: ReactNode;
  /** When set, this exact text must be typed before the action button turns on. */
  phrase?: string;
  /** Label of the action button. */
  confirmLabel?: string;
  /** Runs the action. The dialog closes when it finishes; a thrown error stays on screen. */
  onConfirm: () => void | Promise<void>;
};

/** Asks before a destructive action. Locked while the action runs. */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  phrase,
  confirmLabel = "삭제",
  onConfirm,
}: ConfirmDialogProps) {
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reset = () => {
    setTyped("");
    setError(null);
  };

  const handleOpenChange = (next: boolean) => {
    if (busy) return;
    if (!next) reset();
    onOpenChange(next);
  };

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      await onConfirm();
      reset();
      onOpenChange(false);
    } catch (e) {
      setError(e instanceof Error && !(e instanceof ApiError) ? e.message : errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const ready = !phrase || typed === phrase;

  return (
    <Modal
      open={open}
      onOpenChange={handleOpenChange}
      title={title}
      description={description}
      locked={busy}
      isAlert
      footer={
        <>
          <Button variant="outline" disabled={busy} onClick={() => handleOpenChange(false)}>
            취소
          </Button>
          <Button variant="destructive" disabled={!ready || busy} onClick={() => void run()}>
            {busy ? "처리 중입니다" : confirmLabel}
          </Button>
        </>
      }
    >
      {phrase ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm text-fg-muted">
            계속하려면 아래 문구가 필요합니다:{" "}
            <code className="rounded-sm bg-raised px-1.5 py-0.5 font-mono font-semibold text-fg">{phrase}</code>
          </p>
          <TextField
            label="위 문구를 그대로 입력하세요"
            value={typed}
            onChange={setTyped}
            disabled={busy}
            autoComplete="off"
            spellCheck={false}
          />
        </div>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
    </Modal>
  );
}
