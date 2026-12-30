"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { TextAreaField } from "@/components/app/text-field";
import { notify } from "@/components/app/notify";
import { PageHeader } from "@/components/app/page-header";
import { Section } from "@/components/app/section";
import { ErrorState, LoadingState, errorMessage } from "@/components/app/states";
import { useMe } from "@/lib/api/me";
import { SHARED_SCOPE, briefLimit, briefTitle, memoryKeys, saveBrief, useBriefs, type BriefScope } from "@/lib/api/memory";
import { useHydrated } from "@/lib/use-hydrated";
import { formatNumber } from "@/lib/format";
import { permits } from "@/lib/rbac";

function describe(scope: string): { title: string; blurb: string } {
  return scope === SHARED_SCOPE
    ? {
        title: briefTitle(scope),
        blurb: "나 프로필입니다. 나, 선호, 교정받은 것만 담고, 드림이 대화를 보고 3,000자 안에서 알아서 고칩니다. 직접 고칠 수도 있습니다. 꼭 지킬 규칙은 각 AI의 지침 파일에 두며, 부딪히면 지침 파일이 이깁니다.",
      }
    : {
        title: briefTitle(scope),
        blurb: `${scope}가 자기 CLAUDE.md처럼 직접 관리합니다. 이 기기에만 맞는 경로·도구·설정. 드림이 고친 것도 바로 반영됩니다.`,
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
 * The briefs every agent session starts with
 * (`GET /memory/api/memory/briefs`): `shared` (the profile the dream keeps) for every agent, then one scope per agent.
 * Admins edit them directly (`PUT /memory/api/memory/brief`), up to the API's `limit` each.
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
        description="에이전트가 세션마다 먼저 읽는 글입니다. 공용 + 자기 칸을 받습니다. 칸은 에이전트가 처음 브리프를 받아 가면 생깁니다."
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
                  <BriefCard key={b.scope} brief={b} limit={briefLimit(briefs.data, b)} canEdit={canEdit} />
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
  const [baseVersion, setBaseVersion] = useState(brief.version);
  const { title, blurb } = describe(brief.scope);
  const edited = editedLine(brief);
  const body = brief.body;
  const total = (draft ?? body).length;
  const tooLong = total > limit;

  const save = useMutation({
    mutationFn: (text: string) => saveBrief(brief.scope, text, baseVersion),
    onSuccess: async () => {
      notify.success(`${title}을 저장했습니다`);
      setDraft(null);
      await queryClient.invalidateQueries({ queryKey: memoryKeys.briefs });
    },
    // The scope may have changed meanwhile: show the new text once the edit is cancelled.
    onError: () => queryClient.invalidateQueries({ queryKey: memoryKeys.briefs }),
  });

  return (
    <Section
      title={title}
      action={
        canEdit && draft === null ? (
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              save.reset();
              setBaseVersion(brief.version);
              setDraft(body);
            }}
          >
            <Pencil aria-hidden />
            고치기
          </Button>
        ) : null
      }
    >
      <p className="text-[12px] text-fg-muted">{blurb}</p>
      {edited ? <p className="text-xs text-fg-faint">{edited}</p> : null}
      <div className="mt-2.5">
      {draft === null ? (
        body.trim() ? (
          <p className="text-sm whitespace-pre-wrap break-words">{body}</p>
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
          <TextAreaField
            label={`${title} 내용`}
            value={draft}
            onChange={setDraft}
            rows={12}
            disabled={save.isPending}
          />
          <p className={tooLong ? "text-xs text-danger" : "text-xs text-fg-muted"} aria-live="polite">
            {formatNumber(total)} / {formatNumber(limit)}자
          </p>
          {save.isError ? (
            <p role="alert" className="text-sm text-danger">
              {errorMessage(save.error)}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button size="sm" type="submit" disabled={save.isPending || tooLong}>
              {save.isPending ? "저장하는 중입니다" : "저장"}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={save.isPending}
              onClick={() => setDraft(null)}
            >
              취소
            </Button>
          </div>
        </form>
      )}
      </div>
    </Section>
  );
}
