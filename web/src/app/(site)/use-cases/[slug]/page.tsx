import { Check } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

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
    <div className="pt-8 lg:pt-14">
      <p className="text-sm text-fg-muted">
        <Link href="/use-cases" className="hover:text-fg">
          쓰임새
        </Link>
        <span aria-hidden> / </span>
        {useCase.label}
      </p>

      <div className="mt-5 grid gap-10 lg:grid-cols-2 lg:gap-16">
        <div>
          <h1 className="text-[26px] leading-[1.3] font-bold text-balance lg:text-[32px]">{useCase.title}</h1>
          <p className="mt-4 text-lg text-fg-muted">{useCase.lead}</p>
          <h2 className="mt-8 text-base font-bold">이럴 때 맞습니다</h2>
          <ul className="mt-3 flex flex-col gap-2.5">
            {useCase.fits.map((fit) => (
              <li key={fit} className="flex items-start gap-2.5 text-base">
                <Check aria-hidden className="mt-0.5 size-4 shrink-0 text-brand" />
                {fit}
              </li>
            ))}
          </ul>
        </div>

        <figure className="self-start bg-raised p-5 lg:p-7">
          <figcaption className="text-sm text-fg-muted">대화 예시</figcaption>
          <ol className="mt-4 flex flex-col gap-4">
            {useCase.example.map((line, i) => (
              <li key={i} className={cn("flex max-w-[88%] flex-col gap-1", line.mine && "items-end self-end")}>
                <span className="text-xs text-fg-muted">{line.who}</span>
                <span
                  className={cn(
                    "rounded-2xl px-4 py-2.5 text-base",
                    line.mine ? "bg-current-fill text-on-current" : "border border-line bg-surface",
                  )}
                >
                  {line.text}
                </span>
              </li>
            ))}
          </ol>
        </figure>
      </div>

      <section className="mt-14 lg:mt-20">
        <h2 className="text-lg font-bold">이렇게 돕니다</h2>
        <ol className="mt-5 grid border-t border-fg md:grid-cols-3 md:gap-8">
          {useCase.steps.map((step) => (
            <li key={step.title} className="border-line py-5 max-md:not-last:border-b">
              <h3 className="text-base font-bold">{step.title}</h3>
              <p className="mt-1.5 text-base text-fg-muted">{step.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-8 flex flex-col gap-6 rounded-xl border border-line p-6 md:flex-row md:items-center">
        <div className="flex-1">
          <h2 className="text-base font-bold">알아 두세요</h2>
          <p className="mt-1.5 text-base text-fg-muted">{useCase.limit}</p>
        </div>
        <Link
          href={useCase.next.href}
          className="inline-flex h-10 shrink-0 items-center justify-center rounded-md bg-current-fill px-5 text-base font-medium text-on-current"
        >
          {useCase.next.label} 보기
        </Link>
      </section>

      <nav aria-label="다른 쓰임새" className="mt-14">
        <h2 className="text-base font-bold">다른 쓰임새</h2>
        <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-2 text-base">
          {USE_CASES.filter((u) => u !== useCase).map((u) => (
            <li key={u.slug}>
              <Link href={caseHref(u)} className="text-fg-muted underline underline-offset-2 hover:text-fg">
                {u.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}
