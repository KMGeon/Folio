"use client";

import { Section } from "@/components/app/section";
import { ErrorState, LoadingState } from "@/components/app/states";
import { useAiSettings, type AiSettings as Ai } from "@/lib/api/ai";

import { AiAdvanced } from "./ai-advanced";
import { AiSetupForm } from "./ai-setup-form";

/**
 * The AI companies behind the memory. One company and its key turn everything on; the keys and
 * the models one by one are folded under it.
 */
export function AiSettings() {
  const settings = useAiSettings();
  return (
    <Section title="AI 모델">
      <p className="text-sm text-fg-muted">
        정리용은 대화를 읽고 기억 페이지를 쓰고, 검색용은 비슷한 기억을 찾습니다. 대화와 기억의 글이 고른 회사로 전송됩니다.
      </p>
      {settings.isPending ? (
        <LoadingState />
      ) : settings.isError ? (
        <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />
      ) : settings.data.fake ? (
        <p className="mt-4 text-sm text-fg-muted">시험용 가짜 모델로 도는 서버입니다 (MEMORY_FAKE_MODELS).</p>
      ) : (
        <Editor ai={settings.data} />
      )}
    </Section>
  );
}

function Editor({ ai }: { ai: Ai }) {
  return (
    <>
      <Missing ai={ai} />
      {/* A saved change arrives as new props; the key starts the form over from what is saved. */}
      <AiSetupForm key={JSON.stringify([ai.llm, ai.embed, ai.providers])} ai={ai} />
      <AiAdvanced ai={ai} />
    </>
  );
}

function Missing({ ai }: { ai: Ai }) {
  const off = [
    ai.llm ? null : "정리용 모델이 없어 새 대화가 기억으로 정리되지 않고 기다립니다.",
    ai.embed ? null : "검색용 모델이 없어 새 기억을 저장할 수 없고, 검색은 같은 낱말만 찾습니다.",
  ].filter((line) => line !== null);
  if (!off.length) return null;
  return (
    <div role="status" className="mt-3 rounded-md bg-raised px-4 py-3 text-sm">
      <p className="font-semibold">아직 설정이 끝나지 않았습니다</p>
      {off.map((line) => (
        <p key={line} className="mt-1 text-fg-muted">
          {line}
        </p>
      ))}
    </div>
  );
}
