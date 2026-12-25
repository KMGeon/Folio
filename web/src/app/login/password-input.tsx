"use client";

import { TextInput, type TextInputSize } from "@astryxdesign/core/TextInput";

import { PASSWORD_MIN } from "@/lib/api/auth";

/** A new password, with the server's length rule said before it is broken. */
export function PasswordInput({
  value,
  onChange,
  label = "새 비밀번호",
  description = `${PASSWORD_MIN}자 이상`,
  size,
  isDisabled,
}: {
  value: string;
  onChange: (value: string) => void;
  label?: string;
  description?: string;
  size?: TextInputSize;
  isDisabled?: boolean;
}) {
  return (
    <TextInput
      label={label}
      description={description}
      type="password"
      value={value}
      onChange={(v) => onChange(v)}
      autoComplete="new-password"
      size={size}
      isDisabled={isDisabled}
    />
  );
}
