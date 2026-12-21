"use client";

import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";

import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { inboxQueryKey, saveRelease, useInboxRelease, type InboxAgent, type InboxRelease } from "@/lib/api/inbox";
import { HANDOFF_VERSION } from "@/lib/inbox/handoff";
import { displayName } from "@/lib/inbox/letters";
import { RELEASE_LABELS, releaseState, releaseTarget, type ReleaseState } from "@/lib/inbox/release";
import { formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

const STATE_TONE: Record<ReleaseState, string> = {
  ok: "bg-brand-muted text-brand",
  waiting: "bg-notice-muted text-notice",
  failed: "bg-danger-muted text-danger",
  silent: "bg-caution-muted text-caution",
  none: "bg-raised text-fg-muted",
};

function StateBadge({ state }: { state: ReleaseState }) {
  return (
    <span className={cn("inline-flex h-6 items-center rounded-full px-2 text-xs font-semibold whitespace-nowrap", STATE_TONE[state])}>
      {RELEASE_LABELS[state]}
    </span>
  );
}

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
  const rows = agents.filter((a) => !a.is_me && a.token_count > 0);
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
        <Button
          variant="primary"
          size="sm"
          icon={<RefreshCw aria-hidden />}
          label={`모두 업데이트 (플러그인 ${latest} · 안내문 v${HANDOFF_VERSION})`}
          isDisabled={busy || !latest}
          onClick={onRelease}
        />
      </div>
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-fg-muted">
          <tr>
            <th className="py-1.5 pr-3 font-medium">에이전트</th>
            <th className="py-1.5 pr-3 font-medium">플러그인</th>
            <th className="py-1.5 pr-3 font-medium">안내문</th>
            <th className="py-1.5 pr-3 font-medium">마지막 점검</th>
            <th className="py-1.5 font-medium">상태</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => {
            const state = releaseState(a, release, now);
            const plugin = releaseTarget(a) === "plugin";
            return (
              <tr key={a.name} className="border-t border-line align-top" data-testid={`release-row-${a.name}`}>
                <td className="py-2 pr-3 font-medium text-fg">{displayName(a.name)}</td>
                <td className={cn("py-2 pr-3 tabular-nums", plugin ? "text-fg" : "text-fg-faint")}>{a.version ?? "—"}</td>
                <td className={cn("py-2 pr-3 tabular-nums", plugin ? "text-fg-faint" : "text-fg")}>
                  {a.handoff_version ? `v${a.handoff_version}` : plugin ? "—" : "보고 없음"}
                </td>
                <td className="py-2 pr-3 text-fg-muted">
                  {a.checked_at ? formatRelative(a.checked_at) : "—"}
                  {a.check_detail ? <span className="block text-xs text-fg-faint">{a.check_detail}</span> : null}
                </td>
                <td className="py-2">
                  <StateBadge state={state} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="text-xs text-fg-muted">
        플러그인(맥북·맥미니)은 세션을 시작할 때와 10분마다 스스로 맞추고, 새 판은 다음 세션부터 적용됩니다. 안내문으로 설치한 에이전트(muse·pickle 등)는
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
    <Dialog isOpen={open} onOpenChange={onOpenChange} purpose="info" width={760}>
      <Layout
        header={<DialogHeader title="에이전트 버전 현황" subtitle="모든 에이전트가 같은 판으로 돌고 있는지 봅니다." />}
        content={
          <LayoutContent>
            <ReleasePanel agents={agents} release={release.data} now={new Date()} busy={busy || release.isPending} onRelease={() => void press()} />
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <div className="flex w-full justify-end">
              <Button label="닫기" variant="primary" onClick={() => onOpenChange(false)} />
            </div>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
