"use client";

import { useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";

import { Modal } from "@/components/app/modal";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { inboxQueryKey, saveRelease, useInboxRelease, type InboxAgent, type InboxRelease } from "@/lib/api/inbox";
import { HANDOFF_VERSION } from "@/lib/inbox/handoff";
import { displayName, lastSeen, recipients } from "@/lib/inbox/letters";
import { RELEASE_LABELS, releaseState, releaseTarget, type ReleaseState } from "@/lib/inbox/release";
import { formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

const STATE_TONE: Record<ReleaseState, BadgeVariant> = {
  ok: "success",
  waiting: "info",
  failed: "destructive",
  silent: "warning",
  none: "default",
};

const CELL = "h-10 px-4 py-1.5 first:pl-0 last:pr-0";

/**
 * Who runs what, against the versions the owner wants, and the [모두 업데이트] button.
 * Both reported versions show; the one the state is measured on is the brighter (see `releaseTarget`).
 * The button writes no letter: it sets the target, and each agent reads it and reports back.
 */
export function ReleasePanel({
  agents,
  release,
  now,
  busy,
  onRelease,
}: {
  agents: InboxAgent[];
  release: InboxRelease | undefined;
  now: Date;
  busy: boolean;
  onRelease: () => void;
}) {
  const latest = release?.latest_plugin_version ?? "";
  // One that is off, or that nothing has connected as yet, has nothing to answer: it would only read as "응답 없음".
  const rows = recipients(agents).filter((a) => lastSeen(a) !== null);
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <p className="min-w-0 flex-1 text-sm text-fg-muted">
          {release?.released_at ? (
            <>
              원하는 판: 플러그인 <span className="font-semibold text-fg">{release.plugin_version}</span> · 안내문{" "}
              <span className="font-semibold text-fg">v{release.handoff_version}</span> · {formatRelative(release.released_at)}{" "}
              {release.released_by}
            </>
          ) : (
            "아직 원하는 판을 정하지 않았습니다. 버튼을 누르면 지금 판이 기준이 됩니다."
          )}
        </p>
        <Button size="sm" disabled={busy || !latest} onClick={onRelease}>
          <RefreshCw aria-hidden />
          {`모두 업데이트 (플러그인 ${latest} · 안내문 v${HANDOFF_VERSION})`}
        </Button>
      </div>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            {["에이전트", "플러그인", "안내문", "마지막 점검", "상태"].map((name) => (
              <TableHead key={name} scope="col" className={cn(CELL, "h-9 text-[12px] text-fg-muted")}>
                {name}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((a) => {
            const state = releaseState(a, release, now);
            const plugin = releaseTarget(a) === "plugin";
            return (
              <TableRow key={a.name} className="hover:bg-transparent" data-testid={`release-row-${a.name}`}>
                <TableCell className={cn(CELL, "font-medium")}>{displayName(a.name)}</TableCell>
                <TableCell className={cn(CELL, "tabular-nums", !plugin && "text-fg-faint")}>{a.version ?? "—"}</TableCell>
                <TableCell className={cn(CELL, "tabular-nums", plugin && "text-fg-faint")}>
                  {a.handoff_version ? `v${a.handoff_version}` : plugin ? "—" : "보고 없음"}
                </TableCell>
                {/* What went wrong is a sentence: this one cell may wrap. */}
                <TableCell className={cn(CELL, "whitespace-normal text-fg-muted")}>
                  {a.checked_at ? formatRelative(a.checked_at) : "—"}
                  {a.check_detail ? <span className="block text-xs text-fg-faint">{a.check_detail}</span> : null}
                </TableCell>
                <TableCell className={CELL}>
                  <Badge variant={STATE_TONE[state]}>{RELEASE_LABELS[state]}</Badge>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <p className="text-xs text-fg-muted">
        플러그인은 세션을 시작할 때와 10분마다 스스로 맞추고, 새 판은 다음 세션부터 적용됩니다. 안내문으로 설치한 에이전트는
        편지로 알리지 않으니, &lsquo;에이전트에 붙일 안내문&rsquo;의 새 판을 직접 붙여 주세요.
      </p>
    </div>
  );
}

/** The status window behind the address book's "버전 현황" button. */
export function ReleaseDialog({
  open,
  onOpenChange,
  agents,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  agents: InboxAgent[];
}) {
  const queryClient = useQueryClient();
  const release = useInboxRelease(open);
  const [busy, setBusy] = useState(false);

  const press = async () => {
    setBusy(true);
    try {
      await saveRelease(HANDOFF_VERSION);
      notify.success("원하는 판을 정했습니다. 에이전트들이 스스로 맞추고 보고합니다");
      await queryClient.invalidateQueries({ queryKey: inboxQueryKey });
    } catch (e) {
      notify.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      width="md"
      title="에이전트 버전 현황"
      description="모든 에이전트가 같은 판으로 돌고 있는지 봅니다."
      footer={<Button onClick={() => onOpenChange(false)}>닫기</Button>}
    >
      <ReleasePanel agents={agents} release={release.data} now={new Date()} busy={busy || release.isPending} onRelease={() => void press()} />
    </Modal>
  );
}
