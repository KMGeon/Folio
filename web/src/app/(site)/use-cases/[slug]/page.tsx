import { Check } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { AgentFace } from "@/components/landing/agent-face";
import { CARD, PixelLink, WRAP } from "@/components/landing/parts";
import { USE_CASES, caseHref } from "@/lib/site/use-cases";
import { cn } from "@/lib/utils";

const find = (slug: string) => USE_CASES.find((u) => u.slug === slug);

export function generateStaticParams() {
  return USE_CASES.map(({ slug }) => ({ slug }));
}

export async function generateMetadata({ params }: PageProps<"/use-cases/[slug]">): Promise<Metadata> {
  const useCase = find((await params).slug);
  return useCase ? { title: useCase.label, description: useCase.summary } : {};
}

export default async function UseCasePage({ params }: PageProps<"/use-cases/[slug]">) {
  const useCase = find((await params).slug);
  if (!useCase) notFound();
  return (
    <>
      <div className="pt-8 lg:pt-12">
        <div className={cn(WRAP, "pb-14 lg:pb-20")}>
      <p className="text-base text-fg-muted">
        <Link href="/use-cases" className="pixel-focus underline-offset-4 hover:underline">
          쓰임새
        </Link>
        <span aria-hidden> / </span>
        {useCase.label}
      </p>

      <div className="mt-5 grid gap-10 lg:grid-cols-2 lg:gap-16">
        <div>
          <h1 className="font-pixel text-[30px] leading-[1.35] font-bold text-balance lg:text-[42px]">{useCase.title}</h1>
          <p className="mt-5 text-[15px] leading-[1.7]">{useCase.lead}</p>
          <h2 className="mt-8 text-[15px] font-bold">이럴 때 맞습니다</h2>
          <ul className="mt-3 flex flex-col gap-2.5">
            {useCase.fits.map((fit) => (
              <li key={fit} className="flex items-start gap-2.5 text-[15px] leading-6">
                <Check aria-hidden className="mt-1 size-4 shrink-0 text-brand" />
                {fit}
              </li>
            ))}
          </ul>
        </div>

        <figure className="self-start">
          <figcaption className="text-base text-fg-muted">대화 예시</figcaption>
          <ol className="mt-4 flex flex-col gap-4">
            {useCase.example.map((line, i) => (
              <li key={i} className={cn("flex max-w-[88%] flex-col gap-1", line.mine && "items-end self-end")}>
                <span className="flex items-center gap-2 font-bold text-fg-muted">
                  <AgentFace name={line.who} className="size-9 shadow-[0_0_0_2px_#0b1f24]" />
                  {line.who}
                </span>
                <span
                  className={cn(
                    "px-4 py-3 text-[15px] leading-[1.55]",
                    line.mine ? "bg-paper text-ink" : "bg-surface",
                  )}
                >
                  {line.text}
                </span>
              </li>
            ))}
          </ol>
        </figure>
      </div>
        </div>
      </div>

      <div className={WRAP}>
      <section className="mt-14 lg:mt-20">
        <h2 className="font-pixel text-[30px] leading-[1.3] font-bold">이렇게 돕니다</h2>
        <ol className="mt-6 grid gap-4 md:grid-cols-3">
          {useCase.steps.map((step, i) => (
            <li key={step.title} className={cn(CARD, "p-6")}>
              <span aria-hidden className="font-pixel text-[30px] leading-none font-bold text-brand">
                {i + 1}
              </span>
              <h3 className="mt-4 text-[18px] leading-6 font-bold">{step.title}</h3>
              <p className="mt-2 text-lg text-fg-muted">{step.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-10 flex flex-col gap-6 bg-[#0b2227] p-6 md:flex-row md:items-center">
        <div className="flex-1">
          <h2 className="text-[15px] font-bold">알아 두세요</h2>
          <p className="mt-1.5 text-lg text-fg-muted">{useCase.limit}</p>
        </div>
        <PixelLink href={useCase.next.href} className="w-fit shrink-0">
          {useCase.next.label} 보기
        </PixelLink>
      </section>

      <nav aria-label="다른 쓰임새" className="mt-14">
        <h2 className="text-[15px] font-bold">다른 쓰임새</h2>
        <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-2 text-lg">
          {USE_CASES.filter((u) => u !== useCase).map((u) => (
            <li key={u.slug}>
              <Link href={caseHref(u)} className="pixel-focus text-fg-muted underline underline-offset-4 hover:text-fg">
                {u.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      </div>
    </>
  );
}
