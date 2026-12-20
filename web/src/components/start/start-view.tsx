"use client";

import { Button } from "@astryxdesign/core/Button";
import { Heading } from "@astryxdesign/core/Heading";
import { Check } from "lucide-react";
import { useState } from "react";

import { CodeBlock } from "@/components/app/code-block";
import { PageHeader } from "@/components/app/page-header";
import { LoadingState } from "@/components/app/states";
import { memoryBaseUrl } from "@/lib/api-docs";
import { useSiteOrigin } from "@/lib/site-origin";

import { START_METHODS, stepsFor, type StartMethod } from "./snippets";

/** How to connect an agent to folio. No server data and no real token; addresses come from the page's origin. */
export function StartView() {
  const origin = useSiteOrigin();
  if (!origin) return <LoadingState />;
  return <Start origin={origin} />;
}

function Start({ origin }: { origin: string }) {
  const [method, setMethod] = useState<StartMethod>("plugin");
  const steps = stepsFor(method, origin);

  return (
    <>
      <PageHeader
        title="시작하기"
        description={`에이전트를 folio에 잇는 방법을 고르세요. 주소는 ${memoryBaseUrl(origin)} 입니다.`}
      />

      <div role="group" aria-label="연결 방법" className="mb-8 grid gap-3 md:grid-cols-3">
        {START_METHODS.map((m) => {
          const selected = m.id === method;
          return (
            <button
              key={m.id}
              type="button"
              aria-pressed={selected}
              onClick={() => setMethod(m.id)}
              className={`flex flex-col gap-1 rounded-lg border bg-surface p-4 text-left transition-colors hover:bg-raised focus-visible:ring-2 focus-visible:ring-brand focus-visible:outline-none ${
                selected ? "border-brand bg-raised" : "border-line"
              }`}
            >
              <span className="flex items-center justify-between gap-2 font-medium text-fg">
                {m.title}
                {selected ? <Check aria-hidden className="size-4 text-brand" /> : null}
              </span>
              <span className="text-sm text-fg-muted">{m.description}</span>
            </button>
          );
        })}
      </div>

      <ol className="flex flex-col gap-6">
        {steps.map((step, index) => (
          <li key={`${method}-${step.title}`} className="flex gap-4">
            <span
              aria-hidden
              className="flex size-7 shrink-0 items-center justify-center rounded-full bg-raised text-sm font-medium text-fg"
            >
              {index + 1}
            </span>
            <div className="flex min-w-0 flex-1 flex-col gap-2">
              <Heading level={2}>{step.title}</Heading>
              <p className="text-sm text-fg-muted">{step.description}</p>
              {step.href ? (
                <div>
                  <Button label="토큰 만들기" variant="primary" size="sm" href={step.href} />
                </div>
              ) : null}
              {step.code ? <CodeBlock code={step.code} language={step.language} /> : null}
            </div>
          </li>
        ))}
      </ol>
    </>
  );
}
