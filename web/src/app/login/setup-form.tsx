"use client";

import { Button } from "@astryxdesign/core/Button";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { PasswordInput } from "@/components/app/password-input";
import { loginMethodsKey, PASSWORD_MIN, setUpMaster } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";

import { useSignIn } from "./use-sign-in";

/** The first visit to a fresh server: makes the master account with the code the install printed. */
export function SetupForm({ next }: { next: string }) {
  const client = useQueryClient();
  const [code, setCode] = useState("");
  const [handle, setHandle] = useState("");
  const [password, setPassword] = useState("");
  const { text, busy, error, submit } = useSignIn(next, async () => {
    try {
      await setUpMaster(code.trim(), handle.trim(), password);
    } catch (e) {
      // Someone made the master meanwhile: show the ordinary sign-in instead.
      if (e instanceof ApiError && e.status === 409) await client.invalidateQueries({ queryKey: loginMethodsKey });
      throw e;
    }
  });
  const ready = code.trim() !== "" && /^[A-Za-z0-9]{2,32}$/.test(handle.trim()) && password.length >= PASSWORD_MIN;

  return (
    <form className="flex flex-col gap-4" onSubmit={(e) => void submit(e)}>
      <p className="text-sm text-fg-muted">{text.setupLead}</p>
      <TextInput
        label={text.code}
        description={text.codeHint}
        value={code}
        onChange={(v) => setCode(v)}
        autoComplete="off"
        size="lg"
      />
      <TextInput
        label={text.handle}
        description={text.handleHint}
        value={handle}
        onChange={(v) => setHandle(v)}
        autoComplete="username"
        size="lg"
      />
      <PasswordInput
        label={text.newPassword}
        description={text.passwordHint(PASSWORD_MIN)}
        value={password}
        onChange={setPassword}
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
        label={busy ? text.creating : text.create}
        isDisabled={busy || !ready}
      />
    </form>
  );
}
