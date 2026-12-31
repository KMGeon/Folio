"use client";

import { useRef, type FormEvent, type ReactNode } from "react";

import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

const WIDTH = { sm: "sm:max-w-[460px]", md: "sm:max-w-[760px]", lg: "sm:max-w-[880px]" } as const;

/**
 * A window over the screen: title, content that scrolls when it is long, and the buttons, which
 * always stay in sight. While `locked`, only a button inside closes it. Closing gives the keyboard
 * back to what opened it.
 */
export function Modal({
  open,
  onOpenChange,
  title,
  description,
  footer,
  width = "sm",
  locked = false,
  isAlert = false,
  onSubmit,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: ReactNode;
  footer: ReactNode;
  width?: keyof typeof WIDTH;
  locked?: boolean;
  /** It asks for a decision or holds something that would be lost: read out at once. */
  isAlert?: boolean;
  /** With it the content and the buttons are one form. */
  onSubmit?: (event: FormEvent) => void;
  children?: ReactNode;
}) {
  const opener = useRef<Element | null>(null);
  const hold = (event: Event) => {
    if (locked) event.preventDefault();
  };
  const content = (
    <>
      {children ? <div className="-mx-4 flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 py-1">{children}</div> : null}
      <DialogFooter className="shrink-0 flex-row flex-wrap justify-end">{footer}</DialogFooter>
    </>
  );
  return (
    <Dialog open={open} onOpenChange={(next) => (next || !locked) && onOpenChange(next)}>
      <DialogContent
        role={isAlert ? "alertdialog" : "dialog"}
        showCloseButton={!locked}
        // Runs before the focus moves into the window: what has it now is what opened the window.
        onOpenAutoFocus={() => {
          opener.current = document.activeElement;
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          if (opener.current instanceof HTMLElement && opener.current.isConnected) opener.current.focus();
        }}
        onEscapeKeyDown={hold}
        onInteractOutside={hold}
        {...(description ? {} : { "aria-describedby": undefined })}
        className={cn("flex max-h-[calc(100dvh-2rem)] flex-col", WIDTH[width])}
      >
        <DialogHeader className="shrink-0 pr-8">
          <DialogTitle className="leading-5 font-semibold wrap-anywhere">{title}</DialogTitle>
          {description ? (
            <DialogDescription asChild>
              <div>{description}</div>
            </DialogDescription>
          ) : null}
        </DialogHeader>
        {onSubmit ? (
          <form onSubmit={onSubmit} className="flex min-h-0 flex-1 flex-col gap-4">
            {content}
          </form>
        ) : (
          content
        )}
      </DialogContent>
    </Dialog>
  );
}
