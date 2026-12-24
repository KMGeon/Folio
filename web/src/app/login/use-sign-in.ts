"use client";

import { useRef, useState, type FormEvent } from "react";

import { errorMessage } from "@/components/app/states";

/** One sign-in request at a time; when it works the page is loaded anew at `next` with the session cookie set. */
export function useSignIn(next: string, send: () => Promise<void>) {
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
      setError(errorMessage(e));
      sending.current = false;
      setBusy(false);
    }
  }

  return { busy, error, submit };
}
