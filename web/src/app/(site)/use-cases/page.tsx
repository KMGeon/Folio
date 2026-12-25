import type { Metadata } from "next";
import Link from "next/link";

import { CARD_LINK, WRAP } from "@/components/landing/parts";
import { PageBanner } from "@/components/site/page-banner";
import { USE_CASES, caseHref } from "@/lib/site/use-cases";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "쓰임새", description: "folio로 할 수 있는 일" };

export default function UseCasesPage() {
  return (
    <>
      <PageBanner
        title={["어떤 일에", "쓰나요?"]}
        lead="folio는 내 에이전트들이 함께 쓰는 기억입니다. 지금 겪는 불편에 가까운 것부터 보세요."
        scene="mail"
        picture="두 에이전트 사이를 오가며 편지를 나르는 다람쥐"
      />
      <ul className={cn(WRAP, "mt-14 grid gap-5 md:grid-cols-2")}>
        {USE_CASES.map((useCase) => (
          <li key={useCase.slug} className="md:first:col-span-2">
            <Link href={caseHref(useCase)} className={cn(CARD_LINK, "flex h-full flex-col p-6 md:p-7")}>
              <span className="font-pixel text-[24px] leading-[1.35] font-bold">{useCase.label}</span>
              <span className="mt-2 text-[15px] leading-6 text-fg-muted">{useCase.summary}</span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
