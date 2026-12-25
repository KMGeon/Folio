"use client";

import { useRef, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

import { Modal } from "./modal";
import { errorMessage } from "./states";

/**
 * A small form in a dialog: one request at a time, the server's words on failure, closed on success.
 * Mount it only while open, so what was typed (a password) goes with it.
 */
export function FormDialog({
  title,
  subtitle,
  submitLabel,
  ready,
  onSubmit,
  onClose,
  children,
}: {
  title: string;
  subtitle?: string;
  submitLabel: string;
  ready: boolean;
  onSubmit: () => Promise<unknown>;
  onClose: () => void;
  children: ReactNode;
}) {
  const sending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready || sending.current) return;
    sending.current = true;
    setBusy(true);
    setError(null);
    try {
      await onSubmit();
      onClose();
    } catch (e) {
      setError(errorMessage(e));
      sending.current = false;
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title={title}
      description={subtitle}
      locked={busy}
      onSubmit={(e) => void submit(e)}
      footer={
        <>
          <Button type="button" variant="outline" disabled={busy} onClick={onClose}>
            취소
          </Button>
          <Button type="submit" disabled={!ready || busy}>
            {busy ? "저장하는 중입니다" : submitLabel}
          </Button>
        </>
      }
    >
      {children}
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
    </Modal>
  );
}
