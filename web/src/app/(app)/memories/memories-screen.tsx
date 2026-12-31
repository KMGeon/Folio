"use client";

import { useRouter, useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/app/page-header";
import { AskView } from "@/components/memory/ask-view";
import { EpisodeView } from "@/components/memory/episode-view";
import { QUESTION_MAX } from "@/lib/api/memory";

/**
 * 기억: ask, and get one sentence with its sources. The question (`?q=`) and the profile live in the
 * address, so going back shows the answer before. `?id=` is one memory in full: other screens link to it.
 */
export function MemoriesScreen() {
  const search = useSearchParams();
  const router = useRouter();
  const id = Number(search.get("id"));
  const profile = search.get("profile") || undefined;
  const question = search.get("q")?.trim().slice(0, QUESTION_MAX) || undefined;

  const ask = (next: string) => {
    const to = new URLSearchParams(profile ? { profile } : undefined);
    to.set("q", next);
    router.push(`/memories?${to}`);
  };

  return (
    <>
      <PageHeader title="기억" />
      {Number.isInteger(id) && id > 0 ? <EpisodeView id={id} /> : <AskView question={question} profile={profile} onAsk={ask} />}
    </>
  );
}
