"use client";

import { useState } from "react";

import { changePassword, PASSWORD_MIN } from "@/lib/api/auth";

import { FormDialog } from "./form-dialog";
import { notify } from "./notify";
import { NewPasswordField } from "./new-password-field";
import { TextField } from "./text-field";

export function ChangePasswordDialog({ onClose }: { onClose: () => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  return (
    <FormDialog
      title="비밀번호 바꾸기"
      subtitle="바꾸면 다른 브라우저에서는 로그아웃됩니다. 에이전트 토큰은 그대로 쓸 수 있습니다."
      submitLabel="바꾸기"
      ready={current !== "" && next.length >= PASSWORD_MIN}
      onSubmit={async () => {
        await changePassword(current, next);
        notify.success("비밀번호를 바꿨습니다");
      }}
      onClose={onClose}
    >
      <TextField
        label="지금 비밀번호"
        type="password"
        value={current}
        onChange={setCurrent}
        autoComplete="current-password"
      />
      <NewPasswordField value={next} onChange={setNext} />
    </FormDialog>
  );
}
