"use client";

import { Button } from "@astryxdesign/core/Button";
import { TextArea } from "@astryxdesign/core/TextArea";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil } from "lucide-react";
import { useState } from "react";

import { notify } from "@/components/app/notify";
import { PageHeader } from "@/components/app/page-header";
import { ErrorState, LoadingState, errorMessage } from "@/components/app/states";
import { useMe } from "@/lib/api/me";
import { BRIEF_LIMIT, SHARED_SCOPE, briefTitle, memoryKeys, saveBrief, useBriefs, type BriefScope } from "@/lib/api/memory";
import { useHydrated } from "@/lib/use-hydrated";
import { formatNumber } from "@/lib/format";
import { permits } from "@/lib/rbac";

function describe(scope: string): { title: string; blurb: string } {
  return scope === SHARED_SCOPE
    ? {
        title: briefTitle(scope),
        blurb: "모든 에이전트가 세션마다 읽습니다. 나에 대한 것(호칭, 말투, 비밀값 규칙)만 둡니다. 나만 고칩니다.",
      }
    : {
        title: briefTitle(scope),
        blurb: `${scope}가 자기 CLAUDE.md처럼 직접 관리합니다. 이 기기에만 맞는 경로·도구·설정. 드림 제안도 바로 반영됩니다.`,
      };
}

/** "마지막 수정: 드림 · 12월 21일 17:40" */
function editedLine(brief: BriefScope): string | null {
  if (!brief.edited_by || !brief.approved_at) return null;
  const who =
    brief.edited_by === "person" ? "나" : brief.edited_by === "dream" ? "드림" : `${brief.edited_by} 에이전트`;
  const when = new Date(brief.approved_at).toLocaleString("ko-KR", {
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
  return `마지막 수정: ${who} · ${when} · ${formatNumber(brief.version)}판`;
}

/**
 * The briefs every agent session starts with, loaded like the user's CLAUDE.md
 * (`GET /memory/api/memory/briefs`): `shared` for every agent, then one scope per agent.
 * Admins edit them directly (`PUT /memory/api/memory/brief`), up to 6,000 characters each.
 */
export function BriefView() {
  const briefs = useBriefs();
  // The side menu may already hold the briefs when this screen hydrates; the server HTML never does.
  const hydrated = useHydrated();
  const canEdit = permits(useMe()?.role, "system:manage");

  return (
    <>
      <PageHeader
        title="브리프"
        description="에이전트가 세션마다 CLAUDE.md처럼 읽는 지침입니다. 공용 + 자기 칸을 받고, 칸마다 6,000자까지 씁니다. 칸은 에이전트가 처음 브리프를 받아 가면 생깁니다."
      />
      {!hydrated || briefs.isPending ? (
        <LoadingState />
      ) : briefs.isError ? (
        <ErrorState error={briefs.error} onRetry={() => void briefs.refetch()} />
      ) : (
        // The shared brief beside the agents' own, on a wide screen.
        <div className="grid items-start gap-3 xl:grid-cols-2">
          {[briefs.data.scopes.filter((b) => b.scope === SHARED_SCOPE), briefs.data.scopes.filter((b) => b.scope !== SHARED_SCOPE)].map(
            (column, i) => (
              <div key={i} className="flex min-w-0 flex-col gap-3">
                {column.map((b) => (
                  <BriefCard key={b.scope} brief={b} limit={briefs.data.limit || BRIEF_LIMIT} canEdit={canEdit} />
                ))}
              </div>
            ),
          )}
        </div>
      )}
    </>
  );
}

function BriefCard({ brief, limit, canEdit }: { brief: BriefScope; limit: number; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<string | null>(null);
  const { title, blurb } = describe(brief.scope);
  const edited = editedLine(brief);
  const body = brief.body;
  const total = (draft ?? body).length;
  const tooLong = total > limit;

  const save = useMutation({
    mutationFn: (text: string) => saveBrief(brief.scope, text),
    onSuccess: async () => {
      notify.success(`${title}을 저장했습니다`);
      setDraft(null);
      await queryClient.invalidateQueries({ queryKey: memoryKeys.briefs });
    },
  });

  return (
    <section aria-label={title} className="flex flex-col gap-2.5 rounded-lg border border-line bg-surface p-4">
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold">{title}</h2>
          <p className="text-[12px] text-fg-muted">{blurb}</p>
          {edited ? <p className="text-xs text-fg-faint">{edited}</p> : null}
        </div>
        {canEdit && draft === null ? (
          <span className="shrink-0">
            <Button size="sm" label="고치기" icon={<Pencil aria-hidden />} onClick={() => setDraft(body)} />
          </span>
        ) : null}
      </header>

      {draft === null ? (
        body.trim() ? (
          <p className="text-sm leading-5 whitespace-pre-wrap break-words">{body}</p>
        ) : (
          <p className="text-sm text-fg-muted">비어 있습니다</p>
        )
      ) : (
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!tooLong) save.mutate(draft);
          }}
        >
          <TextArea label={`${title} 내용`} value={draft} onChange={setDraft} rows={12} isDisabled={save.isPending} />
          <p className={tooLong ? "text-xs text-danger" : "text-xs text-fg-muted"} aria-live="polite">
            {formatNumber(total)} / {formatNumber(limit)}자
          </p>
          {save.isError ? (
            <p role="alert" className="text-sm text-danger">
              {errorMessage(save.error)}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button
              type="submit"
              variant="primary"
              size="sm"
              label={save.isPending ? "저장하는 중입니다" : "저장"}
              isDisabled={save.isPending || tooLong}
            />
            <Button size="sm" label="취소" isDisabled={save.isPending} onClick={() => setDraft(null)} />
          </div>
        </form>
      )}
    </section>
  );
}
