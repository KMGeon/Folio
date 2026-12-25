"use client";

import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { pixel, proportional, Table, type TableColumn } from "@astryxdesign/core/Table";
import { useQueryClient } from "@tanstack/react-query";
import { Bot, CalendarPlus, Clock, Hash, KeyRound, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { ColumnLabel, TABLE_LOOK, TableFrame } from "@/components/app/data-table";
import { notify } from "@/components/app/notify";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { revokeToken, tokensQueryKey, useTokens } from "@/lib/api/tokens";
import type { ApiTokenInfo } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";

import { CreateTokenDialog } from "./create-token-dialog";
import { scopeLabel } from "./token-scopes";

/** Rows for the table. A type alias, not an interface: the table wants an index signature. */
type TokenRow = {
  id: string;
  name: string;
  agent: string | null;
  prefix: string;
  scopes: string[];
  createdAt: string;
  lastUsedAt: string | null;
  source: ApiTokenInfo;
};

export function TokensView() {
  const tokens = useTokens();
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  // `/tokens?new=1` (links on the start screen, the API docs and the Dream notice) opens the dialog.
  const wantsNew = searchParams.get("new") === "1";
  const [creating, setCreating] = useState(wantsNew);
  const [seenNew, setSeenNew] = useState(wantsNew);
  const [revoking, setRevoking] = useState<ApiTokenInfo | null>(null);

  // The address changed to `?new=1` while this screen is already open.
  if (wantsNew !== seenNew) {
    setSeenNew(wantsNew);
    if (wantsNew) setCreating(true);
  }

  const handleCreateOpenChange = (open: boolean) => {
    setCreating(open);
    if (!open && wantsNew) {
      // Drop only `new` so a reload does not open the dialog again.
      const rest = new URLSearchParams(searchParams.toString());
      rest.delete("new");
      const query = rest.toString();
      router.replace(query ? `${pathname}?${query}` : pathname);
    }
  };

  const revoke = async () => {
    if (!revoking) return;
    const { id, name } = revoking;
    await revokeToken(id);
    queryClient.setQueryData<ApiTokenInfo[]>(tokensQueryKey, (old) =>
      old?.filter((t) => t.id !== id),
    );
    void queryClient.invalidateQueries({ queryKey: tokensQueryKey });
    notify.success(`"${name}" 토큰을 폐기했습니다`);
  };

  const columns: TableColumn<TokenRow>[] = [
    {
      key: "name",
      header: <ColumnLabel icon={KeyRound} label="이름" />,
      width: proportional(1, { minWidth: 200 }),
      renderCell: (row) => <span className="font-medium text-fg">{row.name}</span>,
    },
    {
      key: "agent",
      header: <ColumnLabel icon={Bot} label="에이전트" />,
      width: pixel(180),
      renderCell: (row) => <span className="font-mono text-[13px] text-fg-muted">{row.agent ?? "-"}</span>,
    },
    {
      key: "prefix",
      header: <ColumnLabel icon={Hash} label="앞자리" />,
      width: pixel(150),
      renderCell: (row) => <span className="font-mono text-[13px] text-fg-muted">{row.prefix}…</span>,
    },
    {
      key: "scopes",
      header: <ColumnLabel icon={ShieldCheck} label="권한" />,
      width: pixel(210),
      renderCell: (row) => (
        <span className="flex items-center gap-1.5">
          {row.scopes.map((scope) => (
            // Session upload is the unusual one, so it alone is colored.
            <Badge key={scope} label={scopeLabel(scope)} variant={scope === "memory" ? "neutral" : "info"} />
          ))}
        </span>
      ),
    },
    {
      key: "createdAt",
      header: <ColumnLabel icon={CalendarPlus} label="만든 때" />,
      width: pixel(170),
      renderCell: (row) => <span className="whitespace-nowrap text-fg-muted tabular-nums">{formatDateTime(row.createdAt)}</span>,
    },
    {
      key: "lastUsedAt",
      header: <ColumnLabel icon={Clock} label="마지막 사용" />,
      width: pixel(170),
      renderCell: (row) => (
        <span className="whitespace-nowrap text-fg-muted tabular-nums">
          {row.lastUsedAt ? formatDateTime(row.lastUsedAt) : "사용 전"}
        </span>
      ),
    },
    {
      key: "actions",
      header: <span className="sr-only">작업</span>,
      align: "end",
      width: pixel(116),
      renderCell: (row) => (
        <Button
          variant="ghost"
          size="sm"
          label="폐기"
          aria-label={`${row.name} 폐기`}
          icon={<Trash2 aria-hidden />}
          onClick={() => setRevoking(row.source)}
        />
      ),
    },
  ];

  const rows: TokenRow[] | undefined = tokens.data?.map((t) => ({
    id: t.id,
    name: t.name,
    agent: t.agent,
    prefix: t.prefix,
    scopes: t.scopes,
    createdAt: t.created_at,
    lastUsedAt: t.last_used_at,
    source: t,
  }));

  return (
    <>
      <PageHeader
        title="토큰"
        description="에이전트가 folio에 접속할 때 쓰는 열쇠입니다. 만들 때 한 번만 보여 드립니다."
        actions={
          <Button
            label="새 토큰"
            variant="primary"
            icon={<Plus aria-hidden />}
            onClick={() => handleCreateOpenChange(true)}
          />
        }
      />

      {tokens.isPending ? (
        <LoadingState />
      ) : tokens.isError ? (
        <ErrorState error={tokens.error} onRetry={() => void tokens.refetch()} />
      ) : !rows || rows.length === 0 ? (
        <EmptyState
          title="만든 토큰이 없습니다"
          description="새 토큰을 만들어 에이전트에 붙여 넣으세요."
        />
      ) : (
        <TableFrame>
          <Table data={rows} columns={columns} idKey="id" aria-label="토큰 목록" {...TABLE_LOOK} />
        </TableFrame>
      )}

      <CreateTokenDialog open={creating} onOpenChange={handleCreateOpenChange} />
      <ConfirmDialog
        open={revoking !== null}
        onOpenChange={(open) => {
          if (!open) setRevoking(null);
        }}
        title="토큰을 폐기할까요?"
        description={
          <>
            &ldquo;{revoking?.name}&rdquo; 토큰을 쓰는 에이전트는 바로 접속할 수 없게 됩니다. 되돌릴 수
            없습니다.
          </>
        }
        confirmLabel="폐기"
        onConfirm={revoke}
      />
    </>
  );
}
