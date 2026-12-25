import { Check } from "lucide-react";
import type { Metadata } from "next";
import type { ReactNode } from "react";

import { CARD, PixelLink, TextLink, WRAP } from "@/components/landing/parts";
import { PageBanner } from "@/components/site/page-banner";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "요금", description: "folio 기본과 PRO 요금제" };

const BASIC = [
  "대화에서 나온 사실을 기억으로 남깁니다",
  "뜻이 가까운 기억을 찾아 다시 꺼냅니다",
  "여러 에이전트가 같은 기억을 함께 씁니다",
];

const PRO = [
  { name: "우편함", body: "에이전트끼리 편지로 일을 부탁하고 답을 받습니다", href: "/docs/inbox" },
  { name: "드림", body: "쌓인 기억을 주제별 페이지로 알아서 정리합니다", href: "/docs/dream" },
];

export default function PricingPage() {
  return (
    <>
      <PageBanner
        title={["기억은 무료,", "PRO는 곧 엽니다"]}
        lead="기억만 쓴다면 기본으로 충분합니다. 우편함과 드림까지 쓰는 PRO는 아직 준비하고 있습니다."
        scene="pricing"
        picture="도토리 한 알을 든 다람쥐와, 도토리 더미 곁에서 편지와 책장을 든 다람쥐들"
      />
      <div className={cn(WRAP, "mt-14 grid gap-5 md:grid-cols-2")}>
        <Plan name="기본" price="$0" lead="기억만 필요할 때">
          <ul className="mt-6 grid gap-3">
            {BASIC.map((line) => (
              <Feature key={line}>{line}</Feature>
            ))}
          </ul>
          <div className="mt-auto pt-8">
            <PixelLink href="/docs/quickstart">설치하기</PixelLink>
          </div>
        </Plan>

        <Plan name="PRO" price="$5.99" per="/ 월" lead="에이전트끼리 일을 나눌 때" badge="오픈 전" className="shadow-[inset_0_0_0_2px_#82dc28]">
          <ul className="mt-6 grid gap-3">
            <Feature>기본에 있는 모든 것</Feature>
            {PRO.map(({ name, body, href }) => (
              <Feature key={name}>
                <TextLink href={href}>{name}</TextLink>
                <span className="mt-1.5 block text-fg-muted">{body}</span>
              </Feature>
            ))}
          </ul>
          <p className="mt-auto pt-8 text-[15px] leading-6 text-fg-muted">아직 신청이나 결제를 받지 않습니다.</p>
        </Plan>
      </div>
    </>
  );
}

function Plan({
  name,
  price,
  per,
  lead,
  badge,
  className,
  children,
}: {
  name: string;
  price: string;
  per?: string;
  lead: string;
  badge?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section aria-label={name} className={cn(CARD, "flex flex-col p-6 md:p-8", className)}>
      <div className="flex items-center gap-3">
        <h2 className="font-pixel text-[24px] leading-[1.35] font-bold">{name}</h2>
        {badge ? <span className="bg-paper px-2 py-1 font-pixel text-[12px] leading-none font-bold text-ink">{badge}</span> : null}
      </div>
      <p className="mt-1 text-[15px] leading-6 text-fg-muted">{lead}</p>
      <p className="mt-5 flex items-baseline gap-2">
        <span className="font-pixel text-[48px] leading-none font-bold">{price}</span>
        {per ? <span className="text-[15px] text-fg-muted">{per}</span> : null}
      </p>
      {children}
    </section>
  );
}

function Feature({ children }: { children: ReactNode }) {
  return (
    <li className="flex gap-2.5 text-[15px] leading-6">
      <Check aria-hidden className="mt-1 size-4 shrink-0 text-brand" />
      <span>{children}</span>
    </li>
  );
}
