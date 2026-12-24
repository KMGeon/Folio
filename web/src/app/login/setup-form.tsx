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
  const { busy, error, submit } = useSignIn(next, async () => {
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
      <p className="text-sm text-fg-muted">처음 여는 서버입니다. 관리자 계정을 만드세요.</p>
      <TextInput
        label="설치 코드"
        description="서버 설정 파일의 FOLIO_SETUP_CODE"
        value={code}
        onChange={(v) => setCode(v)}
        autoComplete="off"
        size="lg"
      />
      <TextInput
        label="아이디"
        description="영문자와 숫자 2~32자"
        value={handle}
        onChange={(v) => setHandle(v)}
        autoComplete="username"
        size="lg"
      />
      <PasswordInput value={password} onChange={setPassword} size="lg" />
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
        label={busy ? "만드는 중입니다" : "관리자 만들기"}
        isDisabled={busy || !ready}
      />
    </form>
  );
}
