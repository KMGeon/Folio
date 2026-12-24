import { ArrowRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { USE_CASES, caseHref } from "@/lib/site/use-cases";

export const metadata: Metadata = { title: "쓰임새", description: "folio로 할 수 있는 일" };

export default function UseCasesPage() {
  return (
    <div className="pt-10 lg:pt-16">
      <h1 className="text-[26px] leading-[1.3] font-bold lg:text-[32px]">어떤 일에 쓰나요?</h1>
      <p className="mt-3 max-w-xl text-base text-fg-muted">
        folio는 내 에이전트들이 함께 쓰는 기억입니다. 지금 겪는 불편에 가까운 것부터 보세요.
      </p>
      <ul className="mt-10 border-t border-line">
        {USE_CASES.map((useCase) => (
          <li key={useCase.slug} className="border-b border-line">
            <Link
              href={caseHref(useCase)}
              className="group grid items-center gap-x-8 gap-y-1 py-6 md:grid-cols-[260px_1fr_auto]"
            >
              <span className="text-lg font-bold underline-offset-4 group-hover:underline">{useCase.label}</span>
              <span className="text-base text-fg-muted">{useCase.summary}</span>
              <ArrowRight aria-hidden className="size-4 text-fg-muted max-md:hidden" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
