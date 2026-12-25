"use client";

import { Button } from "@astryxdesign/core/Button";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useState } from "react";

import { passwordLogin } from "@/lib/api/auth";

import { useSignIn } from "./use-sign-in";

export function PasswordForm({ next }: { next: string }) {
  const [handle, setHandle] = useState("");
  const [password, setPassword] = useState("");
  const { text, busy, error, submit } = useSignIn(next, () => passwordLogin(handle.trim(), password));

  return (
    <form className="flex flex-col gap-4" onSubmit={(e) => void submit(e)}>
      <TextInput label={text.handle} value={handle} onChange={(v) => setHandle(v)} autoComplete="username" size="lg" />
      <TextInput
        label={text.password}
        type="password"
        value={password}
        onChange={(v) => setPassword(v)}
        autoComplete="current-password"
        size="lg"
      />
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
      <Button
        type="submit"
        variant="primary"
        size="lg"
        width="100%"
        label={busy ? text.submitting : text.submit}
        isDisabled={busy || !handle.trim() || !password}
      />
    </form>
  );
}
