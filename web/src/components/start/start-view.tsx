"use client";

import { BookOpen, Bot, Braces, Link2, Mail, Orbit, SquareTerminal } from "lucide-react";
import { useState, type ReactNode } from "react";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { CodeBlock } from "@/components/app/code-block";
import { PageHeader } from "@/components/app/page-header";
import { Segmented } from "@/components/app/segmented";
import { LoadingState } from "@/components/app/states";
import { useSiteOrigin } from "@/lib/site-origin";
import { cn } from "@/lib/utils";

import { ClaudeMark, CurlMark, McpMark, OpenAiMark, PythonMark } from "./brand-marks";
import { INSTALL_WAYS, type InstallOption, type InstallStep, type InstallWay } from "./snippets";

const WAY_ICON: Record<InstallWay["id"], ReactNode> = {
  plugin: <Bot aria-hidden className="size-4" />,
  code: <Braces aria-hidden className="size-4" />,
  mcp: <McpMark />,
};

const OPTION_ICON: Record<InstallOption["id"], ReactNode> = {
  "claude-code": <ClaudeMark />,
  codex: <OpenAiMark />,
  antigravity: <Orbit aria-hidden className="size-4" />,
  python: <PythonMark />,
  cli: <SquareTerminal aria-hidden className="size-4" />,
  curl: <CurlMark />,
  "mcp-url": <Link2 aria-hidden className="size-4" />,
  "mcp-command": <SquareTerminal aria-hidden className="size-4" />,
  hermes: <Mail aria-hidden className="size-4" />,
};

/** How to install folio in an agent or an app. No server data and no real token; addresses come from the page's origin. */
export function StartView() {
  const origin = useSiteOrigin();
  if (!origin) return <LoadingState />;
  return <Install origin={origin} />;
}

function Install({ origin }: { origin: string }) {
  // `/start?tool=antigravity` (the inbox sends people here) opens that tab.
  const tool = useSearchParams().get("tool");
  const [way, setWay] = useState(() => INSTALL_WAYS.find((w) => w.options.some((o) => o.id === tool)) ?? INSTALL_WAYS[0]);
  const [option, setOption] = useState(() => way.options.find((o) => o.id === tool) ?? way.options[0]);

  const pickWay = (next: InstallWay) => {
    if (next.id === way.id) return;
    setWay(next);
    setOption(next.options[0]);
  };

  return (
    <>
      <PageHeader
        title="folio 설치"
        description="토큰 하나를 여러 프로그램이 같이 쓰고, 에이전트 이름은 프로그램마다 정합니다. 붙일 곳을 고르고 순서대로 따라 하세요."
        actions={
          <Button asChild variant="outline" size="sm">
            <Link href={`/docs/${option.guide}`}>
              <BookOpen aria-hidden />
              {option.label} 상세 안내
            </Link>
          </Button>
        }
      />

      <div role="group" aria-label="설치 방법" className="mb-3 grid gap-3 md:grid-cols-3">
        {INSTALL_WAYS.map((w) => (
          <WayCard key={w.id} way={w} selected={w.id === way.id} onPick={() => pickWay(w)} />
        ))}
      </div>

      <div className="mb-6">
        <Segmented
          label={`${way.title} 종류`}
          size="default"
          value={option.id}
          onChange={(id) => setOption(way.options.find((o) => o.id === id) ?? way.options[0])}
          options={way.options.map((o) => ({ value: o.id, label: o.label, icon: OPTION_ICON[o.id] }))}
        />
      </div>

      <ol aria-label={`${option.label} 설치 순서`}>
        {option.steps(origin).map((step, index) => (
          <Step key={`${option.id}-${step.title}`} step={step} number={index + 1} />
        ))}
      </ol>
    </>
  );
}

function WayCard({ way, selected, onPick }: { way: InstallWay; selected: boolean; onPick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onPick}
      className={cn(
        "flex cursor-pointer items-center gap-3 rounded-lg border bg-surface px-4 py-3 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-fg",
        selected ? "border-brand" : "border-line hover:border-line-strong",
      )}
    >
      <span
        className={cn(
          "inline-flex size-9 shrink-0 items-center justify-center rounded-md bg-raised",
          selected ? "text-brand" : "text-fg-muted",
        )}
      >
        {WAY_ICON[way.id]}
      </span>
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="text-base font-semibold text-fg">{way.title}</span>
        <span className="text-[13px] text-fg-muted">{way.description}</span>
      </span>
    </button>
  );
}

/** A numbered step on a line running down to the next one: what to do on the left, the code on the right from 1024px. */
function Step({ step, number }: { step: InstallStep; number: number }) {
  return (
    <li className="group relative flex gap-4 pb-8 last:pb-0">
      <span aria-hidden className="absolute top-6 bottom-0 left-3 w-px bg-line group-last:hidden" />
      <span
        aria-hidden
        className="relative flex size-6 shrink-0 items-center justify-center rounded-full bg-fg text-[12px] font-bold text-body tabular-nums"
      >
        {number}
      </span>
      <div className="grid min-w-0 flex-1 gap-3 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:gap-8">
        <div className="flex flex-col items-start gap-1">
          <h2 className="text-base font-semibold">{step.title}</h2>
          <p className="text-[13px] text-fg-muted">{step.description}</p>
        </div>
        {step.link ? (
          <div>
            <Button asChild>
              <Link href={step.link.href}>
                {step.link.label}
              </Link>
            </Button>
          </div>
        ) : null}
        {step.code ? <CodeBlock code={step.code} language={step.language} title={step.where} /> : null}
      </div>
    </li>
  );
}
