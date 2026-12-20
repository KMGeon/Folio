"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api/client";
import { useMe } from "@/lib/api/me";
import { permits, type Role } from "@/lib/rbac";
import { ErrorState, LoadingState } from "@/components/app/states";

type Account = { id: string; handle: string; role: Role };
const key = ["accounts"];

export function AccountRoles() {
  const me = useMe();
  if (!permits(me?.role, "accounts:manage")) return null;
  return <RoleEditor />;
}

function RoleEditor() {
  const client = useQueryClient();
  const accounts = useQuery({ queryKey: key, queryFn: () => apiFetch<Account[]>("/api/accounts") });
  const change = useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) => apiFetch<Account>(`/api/accounts/${id}/role`, {
      method: "PATCH", body: JSON.stringify({ role }),
    }),
    onSuccess: () => client.invalidateQueries({ queryKey: key }),
  });
  return (
    <section className="mt-8 rounded-lg border border-line bg-surface p-5" aria-labelledby="account-roles-title">
      <h2 id="account-roles-title" className="text-lg font-semibold">계정 권한</h2>
      <p className="mt-1 text-sm text-fg-muted">마스터만 역할을 변경할 수 있습니다. 마스터 역할은 이 화면에서 변경할 수 없습니다.</p>
      {accounts.isPending ? <LoadingState /> : accounts.isError ? (
        <ErrorState error={accounts.error} onRetry={() => void accounts.refetch()} />
      ) : (
        <ul className="mt-4 divide-y divide-line">
          {accounts.data.map((account) => (
            <li key={account.id} className="flex items-center justify-between gap-4 py-3">
              <span>{account.handle}</span>
              {account.role === "master" ? <span>마스터</span> : (
                <select
                  aria-label={`${account.handle} 역할`}
                  className="rounded border border-line bg-surface px-3 py-2 text-fg"
                  value={account.role}
                  disabled={change.isPending}
                  onChange={(event) => change.mutate({ id: account.id, role: event.target.value })}
                >
                  <option value="member">구성원</option>
                  <option value="admin">관리자</option>
                </select>
              )}
            </li>
          ))}
        </ul>
      )}
      {change.isError ? <p role="alert" className="mt-3 text-danger">권한을 변경하지 못했습니다. 다시 시도해 주세요.</p> : null}
      {change.isSuccess ? <p role="status" className="mt-3 text-fg-muted">권한이 변경되었습니다. 다른 서버의 에이전트 토큰에는 최대 5분 뒤 반영됩니다.</p> : null}
    </section>
  );
}
