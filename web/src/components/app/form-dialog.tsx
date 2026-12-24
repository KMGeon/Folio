"use client";

import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { useRef, useState, type FormEvent, type ReactNode } from "react";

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
    <Dialog isOpen onOpenChange={(open) => !open && !busy && onClose()} purpose={busy ? "required" : "form"} width={460}>
      <form onSubmit={(e) => void submit(e)}>
        <Layout
          header={<DialogHeader title={title} subtitle={subtitle} />}
          content={
            <LayoutContent>
              <div className="flex flex-col gap-4">
                {children}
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
                <Button label="취소" isDisabled={busy} onClick={onClose} />
                <Button type="submit" variant="primary" label={busy ? "저장하는 중입니다" : submitLabel} isDisabled={!ready || busy} />
              </div>
            </LayoutFooter>
          }
        />
      </form>
    </Dialog>
  );
}
