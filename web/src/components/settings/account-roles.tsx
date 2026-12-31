"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { TextField } from "@/components/app/text-field";
import { FormDialog } from "@/components/app/form-dialog";
import { NewPasswordField } from "@/components/app/new-password-field";
import { Section } from "@/components/app/section";
import { SelectField } from "@/components/app/select-field";
import { ErrorState, errorMessage } from "@/components/app/states";
import { PASSWORD_MIN, useLoginMethods, type Account } from "@/lib/api/auth";
import { apiFetch } from "@/lib/api/client";
import { useMe } from "@/lib/api/me";
import { permits } from "@/lib/rbac";

const key = ["accounts"];
const ROLES = [
  { value: "member", label: "구성원" },
  { value: "admin", label: "관리자" },
];
const send = (path: string, method: string, body: unknown) =>
  apiFetch<Account>(`/api/accounts${path}`, { method, body: JSON.stringify(body) });

export function AccountRoles() {
  const me = useMe();
  if (!permits(me?.role, "accounts:manage")) return null;
  return <RoleEditor />;
}

function RoleEditor() {
  const client = useQueryClient();
  const accounts = useQuery({ queryKey: key, queryFn: () => apiFetch<Account[]>("/api/accounts") });
  const refresh = () => client.invalidateQueries({ queryKey: key });
  const change = useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) => send(`/${id}/role`, "PATCH", { role }),
    onSuccess: refresh,
  });
  const stop = useMutation({
    mutationFn: ({ id, disabled }: { id: string; disabled: boolean }) => send(`/${id}/disabled`, "PATCH", { disabled }),
    onSuccess: refresh,
  });
  // With Google sign-in there are no passwords to give out; people come in by the allowed-email list.
  const login = useLoginMethods();
  const hasPasswords = login.data?.password === true;
  const [adding, setAdding] = useState(false);
  const [resetting, setResetting] = useState<Account | null>(null);
  const busy = change.isPending || stop.isPending;

  // The master alone, with nobody to add from here: there is nothing to manage, so no card.
  if (accounts.isPending || login.isPending) return null;
  if (accounts.data?.length === 1 && !hasPasswords) return null;

  return (
    <Section
      title="계정 권한"
      action={
        hasPasswords ? (
          <Button variant="outline" size="sm" onClick={() => setAdding(true)}>
            계정 추가
          </Button>
        ) : null
      }
    >
      <p className="text-sm text-fg-muted">
        마스터만 역할을 변경할 수 있습니다. 정지한 계정은 로그인과 토큰이 모두 막히고, 기억은 지워지지 않습니다.
      </p>
      {accounts.isError ? (
        <ErrorState error={accounts.error} onRetry={() => void accounts.refetch()} />
      ) : (
        <ul className="mt-2 divide-y divide-line">
          {accounts.data.map((account) => (
            <li key={account.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3">
              <span className={account.disabled ? "text-fg-muted" : undefined}>
                {account.handle}
                {account.disabled ? " (정지됨)" : ""}
              </span>
              {account.role === "master" ? (
                <span>마스터</span>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <SelectField
                    label={`${account.handle} 역할`}
                    hideLabel
                    size="sm"
                    value={account.role}
                    disabled={busy}
                    options={ROLES}
                    onChange={(role) => change.mutate({ id: account.id, role })}
                    className="w-24"
                  />
                  {hasPasswords ? (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={busy}
                      onClick={() => setResetting(account)}
                    >
                      비밀번호 재설정
                    </Button>
                  ) : null}
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={busy}
                    onClick={() => stop.mutate({ id: account.id, disabled: !account.disabled })}
                  >
                    {account.disabled ? "다시 쓰기" : "정지"}
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {change.isError || stop.isError ? (
        <p role="alert" className="mt-3 text-danger">
          {errorMessage(change.error ?? stop.error)}
        </p>
      ) : null}
      {change.isSuccess || stop.isSuccess ? (
        <p role="status" className="mt-3 text-fg-muted">
          변경되었습니다. 다른 서버의 에이전트 토큰에는 최대 5분 뒤 반영됩니다.
        </p>
      ) : null}
      {adding ? <AddAccount onDone={refresh} onClose={() => setAdding(false)} /> : null}
      {resetting ? <ResetPassword account={resetting} onDone={refresh} onClose={() => setResetting(null)} /> : null}
    </Section>
  );
}

type DialogProps = { onDone: () => Promise<void>; onClose: () => void };

function AddAccount({ onDone, onClose }: DialogProps) {
  const [handle, setHandle] = useState("");
  const [password, setPassword] = useState("");
  return (
    <FormDialog
      title="계정 추가"
      subtitle="구성원으로 만들어집니다. 아이디와 비밀번호를 그 사람에게 전하고, 로그인한 뒤 비밀번호를 바꾸게 하세요."
      submitLabel="추가"
      ready={/^[A-Za-z0-9]{2,32}$/.test(handle.trim()) && password.length >= PASSWORD_MIN}
      onSubmit={async () => {
        await send("", "POST", { handle: handle.trim(), password });
        await onDone();
      }}
      onClose={onClose}
    >
      <TextField
        label="아이디"
        description="영문자와 숫자 2~32자"
        value={handle}
        onChange={setHandle}
        autoComplete="off"
      />
      <NewPasswordField value={password} onChange={setPassword} label="비밀번호" />
    </FormDialog>
  );
}

function ResetPassword({ account, onDone, onClose }: DialogProps & { account: Account }) {
  const [password, setPassword] = useState("");
  return (
    <FormDialog
      title={`${account.handle} 비밀번호 재설정`}
      subtitle="이 계정은 모든 브라우저에서 로그아웃됩니다."
      submitLabel="재설정"
      ready={password.length >= PASSWORD_MIN}
      onSubmit={async () => {
        await send(`/${account.id}/password`, "PUT", { password });
        await onDone();
      }}
      onClose={onClose}
    >
      <NewPasswordField value={password} onChange={setPassword} />
    </FormDialog>
  );
}
