"use client";

import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useId, useState, type ReactNode } from "react";

import { ApiError } from "@/lib/api/client";

import { errorMessage } from "./states";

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

/**
 * Asks before a destructive action. Locked while the action runs.
 * Built like Astryx's AlertDialog (role="alertdialog", title and description wired up),
 * which itself takes only a plain-text description and no input.
 */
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
  const id = useId();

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
    <Dialog
      isOpen={open}
      onOpenChange={handleOpenChange}
      purpose={busy ? "required" : "form"}
      width={440}
      role="alertdialog"
      aria-describedby={`${id}-description`}
    >
      <Layout
        header={<DialogHeader title={title} />}
        content={
          <LayoutContent>
            <div className="flex flex-col gap-4">
              <div id={`${id}-description`} className="text-sm leading-relaxed text-fg-muted">
                {description}
              </div>

              {phrase ? (
                <div className="flex flex-col gap-2">
                  {/* The Astryx label takes plain text only, so the phrase gets its own emphasized line. */}
                  <p className="text-sm text-fg-muted">
                    계속하려면 아래 문구가 필요합니다:{" "}
                    <code className="rounded-sm bg-raised px-1.5 py-0.5 font-mono font-semibold text-fg">
                      {phrase}
                    </code>
                  </p>
                  <TextInput
                    label="위 문구를 그대로 입력하세요"
                    value={typed}
                    onChange={(value) => setTyped(value)}
                    isDisabled={busy}
                    autoComplete="off"
                    hasSpellCheck={false}
                  />
                </div>
              ) : null}

              {error ? (
                <p role="alert" className="text-sm text-danger">
                  {error}
                </p>
              ) : null}
            </div>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <div className="flex w-full flex-wrap justify-end gap-2">
              <Button label="취소" isDisabled={busy} onClick={() => handleOpenChange(false)} />
              <Button
                label={busy ? "처리 중입니다" : confirmLabel}
                variant="destructive"
                isDisabled={!ready || busy}
                onClick={() => void run()}
              />
            </div>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
