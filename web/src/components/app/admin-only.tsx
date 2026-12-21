"use client";

import { permits } from "@/lib/rbac";

import { EmptyState as AstryxEmptyState } from "@astryxdesign/core/EmptyState";
import { ShieldAlert } from "lucide-react";
import type { ReactNode } from "react";

import { useMeQuery } from "@/lib/api/me";
import { useHydrated } from "@/lib/use-hydrated";

import { ErrorState, LoadingState } from "./states";

/** Renders children only for admin accounts. folio-api enforces the same rule. */
export function AdminOnly({ children }: { children: ReactNode }) {
  const me = useMeQuery();
  // Until hydrated, render what the server rendered (no account yet).
  const hydrated = useHydrated();

  if (!hydrated || me.isPending) {
    return <LoadingState />;
  }
  if (me.isError) {
    return <ErrorState error={me.error} onRetry={() => void me.refetch()} />;
  }
  if (!permits(me.data.role, "system:manage")) {
    return (
      <div className="rounded-lg border border-line bg-surface px-6 py-10">
        <AstryxEmptyState
          isCompact
          title="관리자만 볼 수 있습니다"
          description="이 화면은 관리자 계정으로 로그인해야 볼 수 있습니다."
          icon={<ShieldAlert className="size-6 text-fg-faint" />}
        />
      </div>
    );
  }
  return <>{children}</>;
}
