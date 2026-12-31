"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Markdown } from "@/components/app/markdown";
import { TextAreaField } from "@/components/app/text-field";
import { notify } from "@/components/app/notify";
import { PageHeader } from "@/components/app/page-header";
import { Section } from "@/components/app/section";
import { ErrorState, LoadingState, errorMessage } from "@/components/app/states";
import { useMe } from "@/lib/api/me";
import { SHARED_SCOPE, briefLimit, memoryKeys, saveBrief, useBriefs, type BriefScope } from "@/lib/api/memory";
import { useHydrated } from "@/lib/use-hydrated";
import { formatNumber } from "@/lib/format";
import { permits } from "@/lib/rbac";
import { cn } from "@/lib/utils";

/** Text being written, and the version it started from. */
type Draft = { text: string; baseVersion: number };

const isShared = (brief: BriefScope) => brief.scope === SHARED_SCOPE;
const nameOf = (brief: BriefScope) => (isShared(brief) ? "공용" : brief.scope);

/** "드림 · 12월 21일", with `time` "드림 · 12월 21일 오후 05:40"; null before the first version. */
function edited(brief: BriefScope, time?: Intl.DateTimeFormatOptions): string | null {
  if (!brief.edited_by || !brief.approved_at) return null;
  const who =
    brief.edited_by === "person" ? "나" : brief.edited_by === "dream" ? "드림" : `${brief.edited_by} 에이전트`;
  return `${who} · ${new Date(brief.approved_at).toLocaleString("ko-KR", { month: "long", day: "numeric", ...time })}`;
}

/** BriefView with `?scope=` from the address. */
export function BriefFromAddress() {
  const pathname = usePathname();
  const router = useRouter();
  const scope = useSearchParams().get("scope") ?? undefined;
  return <BriefView scope={scope} onPick={(next) => router.replace(`${pathname}?scope=${encodeURIComponent(next)}`, { scroll: false })} />;
}

/**
 * The briefs every agent session starts with (`GET /memory/api/memory/briefs`): `shared` (the profile
 * the dream keeps) for every agent, then one scope per agent. A list of them and the one picked, drawn
 * from its markdown. Admins edit it in place (`PUT /memory/api/memory/brief`), up to the API's `limit` each.
 */
export function BriefView({ scope, onPick }: { scope?: string; onPick: (scope: string) => void }) {
  const briefs = useBriefs();
  // The side menu may already hold the briefs when this screen hydrates; the server HTML never does.
  const hydrated = useHydrated();
  const canEdit = permits(useMe()?.role, "system:manage");
  // Kept here, by scope: looking at another scope does not lose what was typed.
  const [drafts, setDrafts] = useState<Record<string, Draft | undefined>>({});

  const scopes = briefs.data?.scopes ?? [];
  const picked = scopes.find((b) => b.scope === scope) ?? scopes.find(isShared) ?? scopes[0];

  return (
    <>
      <PageHeader title="브리프" description="에이전트가 세션마다 먼저 읽는 글입니다. 공용 칸과 자기 칸을 받습니다." />
      {!hydrated || briefs.isPending ? (
        <LoadingState />
      ) : briefs.isError ? (
        <ErrorState error={briefs.error} onRetry={() => void briefs.refetch()} />
      ) : (
        <div className="grid items-start gap-3 lg:grid-cols-[200px_minmax(0,1fr)]">
          <ScopeList scopes={scopes} picked={picked} drafts={drafts} onPick={onPick} />
          {/* All stay mounted, so a save that fails while another scope is on show is still told on its own card. */}
          {scopes.map((b) => (
            <div key={b.scope} hidden={b !== picked} className="min-w-0">
              <BriefCard
                brief={b}
                limit={briefLimit(briefs.data, b)}
                canEdit={canEdit}
                draft={drafts[b.scope]}
                onDraft={(draft) => setDrafts((all) => ({ ...all, [b.scope]: draft }))}
              />
            </div>
          ))}
        </div>
      )}
    </>
  );
}

/** Every scope with who wrote it last. Beside the text from 1024px, above it on a narrower screen. */
function ScopeList({
  scopes,
  picked,
  drafts,
  onPick,
}: {
  scopes: BriefScope[];
  picked: BriefScope | undefined;
  drafts: Record<string, Draft | undefined>;
  onPick: (scope: string) => void;
}) {
  return (
    <nav aria-label="브리프 칸" className="min-w-0 lg:sticky lg:top-15">
      <ul className="flex flex-wrap gap-0.5 lg:flex-col">
        {scopes.map((b) => {
          const active = b === picked;
          return (
            <li key={b.scope} className={cn("min-w-0", isShared(b) && "lg:mb-2 lg:border-b lg:border-line lg:pb-2")}>
              <button
                type="button"
                aria-current={active ? "true" : undefined}
                onClick={() => onPick(b.scope)}
                className={cn(
                  "relative flex w-full min-w-0 flex-col rounded-md py-2 pr-3 pl-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-fg",
                  active ? "bg-brand-muted" : "hover:bg-raised",
                )}
              >
                {active ? <span aria-hidden className="absolute inset-y-1 left-0 w-1 bg-olive" /> : null}
                <span className={cn("max-w-full truncate text-base font-semibold", active && "text-brand")}>{nameOf(b)}</span>{" "}
                <span className="max-w-full truncate text-[12px] text-fg-muted">
                  {drafts[b.scope] ? "고치는 중" : b.body.trim() ? edited(b) : "비어 있음"}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function BriefCard({
  brief,
  limit,
  canEdit,
  draft,
  onDraft,
}: {
  brief: BriefScope;
  limit: number;
  canEdit: boolean;
  draft: Draft | undefined;
  onDraft: (draft: Draft | undefined) => void;
}) {
  const queryClient = useQueryClient();
  const name = nameOf(brief);
  const last = edited(brief, { hour: "2-digit", minute: "2-digit" });

  const save = useMutation({
    mutationFn: ({ text, baseVersion }: Draft) => saveBrief(brief.scope, text, baseVersion),
    onSuccess: async () => {
      notify.success(`${name} 칸을 저장했습니다`);
      onDraft(undefined);
      await queryClient.invalidateQueries({ queryKey: memoryKeys.briefs });
    },
    // The scope may have changed meanwhile: show the new text once the edit is cancelled.
    onError: () => queryClient.invalidateQueries({ queryKey: memoryKeys.briefs }),
  });

  return (
    <Section
      title={name}
      isFlush
      note={
        <>
          {isShared(brief) ? "모든 에이전트가 읽습니다" : `${name}만 읽습니다`}
          {last ? ` · 마지막 수정: ${last} · ${formatNumber(brief.version)}판` : null}
        </>
      }
      action={
        canEdit && !draft ? (
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              save.reset();
              onDraft({ text: brief.body, baseVersion: brief.version });
            }}
          >
            <Pencil aria-hidden />
            고치기
          </Button>
        ) : (
          // As high as the button, so the text does not jump when the edit opens.
          <span aria-hidden className="h-7" />
        )
      }
    >
      <div className="border-t border-line px-4 py-5 md:px-6">
        {/* Lines a reader can follow: at most 760px. */}
        <div className="max-w-[760px]">
          {draft ? (
            <BriefEditor
              brief={brief}
              text={draft.text}
              limit={limit}
              saving={save.isPending}
              error={save.isError ? errorMessage(save.error) : null}
              onChange={(text) => onDraft({ ...draft, text })}
              onSave={() => save.mutate(draft)}
              onCancel={() => onDraft(undefined)}
            />
          ) : brief.body.trim() ? (
            <Markdown>{brief.body}</Markdown>
          ) : (
            <p className="text-lg text-fg-muted">비어 있습니다{canEdit ? ". 고치기를 눌러 첫 줄을 적을 수 있습니다" : null}</p>
          )}
        </div>
      </div>
    </Section>
  );
}

function BriefEditor({
  brief,
  text,
  limit,
  saving,
  error,
  onChange,
  onSave,
  onCancel,
}: {
  brief: BriefScope;
  text: string;
  limit: number;
  saving: boolean;
  error: string | null;
  onChange: (text: string) => void;
  onSave: () => void;
  onCancel: () => void;
}) {
  const tooLong = text.length > limit;
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (!tooLong) onSave();
      }}
    >
      <TextAreaField
        label={`${nameOf(brief)} 내용`}
        hideLabel
        description={
          isShared(brief)
            ? "드림도 대화를 보고 이 칸을 고칩니다. 꼭 지킬 규칙은 각 AI의 지침 파일에 두세요. 부딪히면 지침 파일이 이깁니다."
            : "이 에이전트에만 맞는 경로, 도구, 설정을 적습니다. 이 에이전트와 드림도 고칩니다."
        }
        value={text}
        onChange={onChange}
        // Scrolls inside, so the buttons under it stay on the screen.
        className="h-[480px] max-h-[60dvh] resize-y px-3.5 py-3 text-base leading-6"
        autoFocus
        disabled={saving}
      />
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
      <div className="flex items-center gap-2">
        <Button size="sm" type="submit" disabled={saving || tooLong}>
          {saving ? "저장하는 중입니다" : "저장"}
        </Button>
        <Button variant="outline" size="sm" type="button" disabled={saving} onClick={onCancel}>
          취소
        </Button>
        <p className={cn("ml-auto text-xs tabular-nums", tooLong ? "text-danger" : "text-fg-muted")} aria-live="polite">
          {formatNumber(text.length)} / {formatNumber(limit)}자
        </p>
      </div>
    </form>
  );
}
