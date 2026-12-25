"use client";

import { PASSWORD_MIN } from "@/lib/api/auth";

import { TextField } from "./text-field";

/** A new password, with the server's length rule said before it is broken. */
export function NewPasswordField({
  value,
  onChange,
  label = "새 비밀번호",
}: {
  value: string;
  onChange: (value: string) => void;
  label?: string;
}) {
  return (
    <TextField
      label={label}
      description={`${PASSWORD_MIN}자 이상`}
      type="password"
      value={value}
      onChange={onChange}
      autoComplete="new-password"
    />
  );
}
