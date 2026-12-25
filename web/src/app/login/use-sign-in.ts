"use client";

import { useRef, useState, type FormEvent } from "react";

import { useLocale } from "@/lib/i18n/locale-context";
import { signInText } from "@/lib/i18n/sign-in";

import { signInError } from "./sign-in-error";

/** One sign-in request at a time; when it works the page is loaded anew at `next` with the session cookie set. */
export function useSignIn(next: string, send: () => Promise<void>) {
  const text = signInText(useLocale());
  const sending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setError(null);
    try {
      await send();
      window.location.assign(next);
    } catch (e) {
      setError(signInError(e, text));
      sending.current = false;
      setBusy(false);
    }
  }

  return { text, busy, error, submit };
}
