"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import { notify } from "@/components/app/notify";
import { StaleNotice } from "@/components/app/stale-notice";
import { ErrorState, LoadingState, errorMessage } from "@/components/app/states";
import {
  flattenPages,
  inboxAgentsKey,
  inboxMessagesQueryKey,
  inboxQueryKey,
  inboxSignature,
  markLetterRead,
  useInboxAgents,
  useInboxMessages,
  useInboxRecent,
  type InboxMessage,
} from "@/lib/api/inbox";
import { assignTones } from "@/lib/inbox/colors";
import { orderAgents, recipients, summarize } from "@/lib/inbox/letters";
import { useHydrated } from "@/lib/use-hydrated";

import { AddressBook } from "./address-book";
import { AgentPanel } from "./agent-panel";
import { Conversation, type ThreadState } from "./conversation";
import { HandoffDialog } from "./handoff-dialog";
import { NewAgentDialog } from "./new-agent-dialog";
import { ReleaseDialog } from "./release-panel";

/**
 * The inbox, laid out like a messenger: the address book on the left (every letter,
 * each agent), and on the right the conversation with the one picked, oldest letter
 * first. The web only reads: agents write to each other, and to the agent that
 * speaks for the owner when a person is needed. Agents and the newest letters
 * are read again every few seconds, so a new letter shows up without a reload.
 */
/** `signalUrl`: the inbox signal address from the deployment, for the handoff document. */
export function InboxView({ signalUrl }: { signalUrl: string | null }) {
  const queryClient = useQueryClient();
  const agents = useInboxAgents();
  const hydrated = useHydrated();
  const recent = useInboxRecent();
  const [selected, setSelected] = useState<string | null>(null);
  const list = useInboxMessages(selected);
  const [handoff, setHandoff] = useState(false);
  const [release, setRelease] = useState(false);
  const [creating, setCreating] = useState(false);
  const [busyIds, setBusyIds] = useState<ReadonlySet<number>>(new Set());

  const ordered = useMemo(() => orderAgents(agents.data?.agents ?? []), [agents.data]);
  const tones = useMemo(() => assignTones(ordered.map((a) => a.name)), [ordered]);
  const summary = useMemo(() => summarize(agents.data), [agents.data]);
  const picked = selected ? ordered.find((a) => a.name === selected) : undefined;

  // A letter written or read anywhere changes this; the open conversation is read again then.
  const recentMessages = recent.data?.messages;
  const newest = recentMessages?.length ? Math.max(...recentMessages.map((m) => m.id)) : undefined;
  const signature = inboxSignature(agents.data, newest);
  const lastSignature = useRef(signature);
  useEffect(() => {
    if (!signature || signature === lastSignature.current) return;
    const first = lastSignature.current === "";
    lastSignature.current = signature;
    if (!first) void queryClient.invalidateQueries({ queryKey: inboxMessagesQueryKey });
  }, [signature, queryClient]);

  const letters: InboxMessage[] = useMemo(() => flattenPages(list.data?.pages), [list.data]);
  // Every letter loaded so far, to tell how an agent last read one.
  const known = useMemo(() => [...letters, ...(recentMessages ?? [])], [letters, recentMessages]);

  const refresh = () => void queryClient.invalidateQueries({ queryKey: inboxQueryKey });

  // Picked once the address book has it, so the conversation opens under its name.
  const showCreated = async (name: string) => {
    await queryClient.invalidateQueries({ queryKey: inboxAgentsKey });
    setSelected(name);
  };

  const markRead = async (id: number) => {
    if (busyIds.has(id)) return;
    setBusyIds((s) => new Set(s).add(id));
    try {
      await markLetterRead(id);
      refresh();
    } catch (e) {
      notify.error("읽음으로 표시하지 못했습니다", errorMessage(e));
    } finally {
      setBusyIds((s) => {
        const next = new Set(s);
        next.delete(id);
        return next;
      });
    }
  };

  let thread: ThreadState;
  if (list.isPending) thread = { status: "loading" };
  else if (list.isError && !list.data) thread = { status: "error", error: list.error, onRetry: () => void list.refetch() };
  else
    thread = {
      status: "ready",
      letters,
      hasMore: list.hasNextPage,
      loadingMore: list.isFetchingNextPage,
      onLoadMore: () => void list.fetchNextPage(),
    };

  let body;
  // The shell's unread badge reads the same agents query, so it may be cached when this
  // screen hydrates; until hydrated, render what the server rendered (loading).
  if (!hydrated || agents.isPending || !agents.data) {
    // The address book holds the page heading; until it is there, a hidden one stands in.
    body = (
      <>
        <h1 className="sr-only">우편함</h1>
        {!hydrated || agents.isPending ? <LoadingState /> : <ErrorState error={agents.error} onRetry={() => void agents.refetch()} />}
      </>
    );
  } else {
    body = (
      <>
        {agents.isError || recent.isError ? (
          <StaleNotice
            error={agents.error ?? recent.error}
            onRetry={() => {
              void agents.refetch();
              void recent.refetch();
            }}
          />
        ) : null}
        <div className="grid h-[calc(100dvh-10.5rem)] min-h-[26rem] grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)] overflow-hidden rounded-xl border border-line bg-surface md:h-[calc(100dvh-6.25rem)] md:min-h-[28rem] md:grid-cols-[17rem_minmax(0,1fr)] md:grid-rows-[minmax(0,1fr)]">
          <AddressBook
            agents={ordered}
            tones={tones}
            summary={summary}
            selected={selected}
            onSelect={setSelected}
            onHandoff={() => setHandoff(true)}
            onNewAgent={() => setCreating(true)}
            onRelease={() => setRelease(true)}
          />
          <Conversation
            key={selected ?? ""}
            agent={picked}
            tones={tones}
            summary={summary}
            agentCount={recipients(ordered).length}
            thread={thread}
            now={new Date(recent.dataUpdatedAt || agents.dataUpdatedAt)}
            busyIds={busyIds}
            onMarkRead={(id) => void markRead(id)}
            details={(close) =>
              picked ? (
                <AgentPanel
                  agent={picked}
                  tone={tones.get(picked.name)}
                  messages={known}
                  onClose={close}
                  onHandoff={() => setHandoff(true)}
                  onChanged={refresh}
                />
              ) : null
            }
          />
        </div>
      </>
    );
  }

  return (
    <>
      {body}
      <HandoffDialog open={handoff} onOpenChange={setHandoff} agents={hydrated ? ordered : []} initialAgent={selected} signalUrl={signalUrl} />
      <NewAgentDialog open={creating} onOpenChange={setCreating} onCreated={(name) => void showCreated(name)} />
      <ReleaseDialog open={release} onOpenChange={setRelease} agents={hydrated ? ordered : []} />
    </>
  );
}
