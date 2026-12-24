"use client";

import { Button } from "@astryxdesign/core/Button";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useState } from "react";

import { passwordLogin } from "@/lib/api/auth";

import { useSignIn } from "./use-sign-in";

export function PasswordForm({ next }: { next: string }) {
  const [handle, setHandle] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, submit } = useSignIn(next, () => passwordLogin(handle.trim(), password));

  return (
    <form className="flex flex-col gap-4" onSubmit={(e) => void submit(e)}>
      <TextInput label="아이디" value={handle} onChange={(v) => setHandle(v)} autoComplete="username" size="lg" />
      <TextInput
        label="비밀번호"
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
        label={busy ? "로그인하는 중입니다" : "로그인"}
        isDisabled={busy || !handle.trim() || !password}
      />
    </form>
  );
}
