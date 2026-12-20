"use client";

import { useToast } from "@astryxdesign/core/Toast";
import { createElement, useEffect, type ReactNode } from "react";

type Kind = "info" | "error";
type Show = (body: ReactNode, type: Kind) => void;

let show: Show | null = null;
/** Messages sent before the outlet mounted; shown as soon as it does. */
const waiting: Array<[ReactNode, Kind]> = [];

function body(message: string, description?: string): ReactNode {
  if (!description) return message;
  return createElement(
    "span",
    { className: "flex flex-col gap-0.5" },
    createElement("span", null, message),
    createElement("span", { className: "opacity-80" }, description),
  );
}

function send(message: string, description: string | undefined, type: Kind) {
  const content = body(message, description);
  if (show) show(content, type);
  else waiting.push([content, type]);
}

/**
 * Short notices in the corner, callable from anywhere (event handlers,
 * mutation callbacks), with an optional second line. Astryx toasts come in two kinds only, so a success
 * notice is an info toast. Error notices stay until dismissed.
 */
export const notify = {
  success: (message: string, description?: string) => send(message, description, "info"),
  error: (message: string, description?: string) => send(message, description, "error"),
};

/** Connects `notify` to the Astryx toast stack. Mounted once in the root providers. */
export function NotifyOutlet() {
  const toast = useToast();
  useEffect(() => {
    show = (body, type) => {
      toast({ body, type });
    };
    for (const [body, type] of waiting.splice(0)) show(body, type);
    return () => {
      show = null;
    };
  }, [toast]);
  return null;
}
