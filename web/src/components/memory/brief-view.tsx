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
import { BRIEF_LIMIT, memoryKeys, saveBrief, useBrief, type Brief, type BriefKind } from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";
import { permits } from "@/lib/rbac";

const KINDS: { kind: BriefKind; title: string; blurb: string }[] = [
  { kind: "USER", title: "USER · 나에 대해", blurb: "에이전트가 늘 알아야 할 나: 말투, 좋아하는 방식, 하지 말 것." },
  { kind: "MEMORY", title: "MEMORY · 지금 기억할 것", blurb: "요즘 하는 일과 정해 둔 것. 드림이 카드로 고치자고 제안하기도 합니다." },
];

/**
 * The two notes every agent session starts with (`GET /memory/api/memory/brief`). Admins may
 * edit them directly (`PUT /memory/api/memory/brief`); together they stay under 4,000 characters.
 */
export function BriefView() {
  const brief = useBrief();
  const canEdit = permits(useMe()?.role, "system:manage");

  return (
    <>
      <PageHeader title="브리프" description="모든 세션이 시작할 때 읽는 두 메모입니다. 둘을 합쳐 4,000자까지 씁니다." />
      {brief.isPending ? (
        <LoadingState />
      ) : brief.isError ? (
        <ErrorState error={brief.error} onRetry={() => void brief.refetch()} />
      ) : (
        <div className="flex flex-col gap-4">
          {KINDS.map((k) => (
            <BriefCard key={k.kind} {...k} brief={brief.data} canEdit={canEdit} />
          ))}
        </div>
      )}
    </>
  );
}

function BriefCard({
  kind,
  title,
  blurb,
  brief,
  canEdit,
}: {
  kind: BriefKind;
  title: string;
  blurb: string;
  brief: Brief;
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<string | null>(null);
  const body = brief[kind] ?? "";
  const other = (kind === "USER" ? brief.MEMORY : brief.USER) ?? "";
  const total = other.length + (draft ?? body).length;
  const tooLong = total > BRIEF_LIMIT;

  const save = useMutation({
    mutationFn: (text: string) => saveBrief(kind, text),
    onSuccess: async () => {
      notify.success(`${kind}를 저장했습니다`);
      setDraft(null);
      await queryClient.invalidateQueries({ queryKey: memoryKeys.brief });
    },
  });

  return (
    <section aria-label={title} className="flex flex-col gap-3 rounded-lg border border-line bg-surface p-5">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-[15px] font-semibold">{title}</h2>
          <p className="text-[13px] text-fg-muted">{blurb}</p>
        </div>
        {canEdit && draft === null ? (
          <Button size="sm" label="고치기" icon={<Pencil aria-hidden />} onClick={() => setDraft(body)} />
        ) : null}
      </header>

      {draft === null ? (
        body.trim() ? (
          <p className="text-sm leading-relaxed whitespace-pre-wrap break-words">{body}</p>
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
          <TextArea label={`${kind} 내용`} value={draft} onChange={setDraft} rows={10} isDisabled={save.isPending} />
          <p className={tooLong ? "text-xs text-danger" : "text-xs text-fg-muted"} aria-live="polite">
            두 메모 합계 {formatNumber(total)} / {formatNumber(BRIEF_LIMIT)}자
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
