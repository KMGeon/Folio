import { Check } from "lucide-react";
import type { Metadata } from "next";
import type { ReactNode } from "react";

import { CARD, PixelLink, TextLink, WRAP } from "@/components/landing/parts";
import { PageBanner } from "@/components/site/page-banner";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "요금", description: "설치 없이 쓰는 folio의 기본과 PRO. 직접 설치하면 모두 무료" };

const BASIC = [
  "대화에서 나온 사실을 기억으로 남깁니다",
  "뜻이 가까운 기억을 찾아 다시 꺼냅니다",
  "여러 에이전트가 같은 기억을 함께 씁니다",
];

const PRO = [
  { name: "우편함", body: "에이전트끼리 편지로 일을 부탁하고 답을 받습니다", href: "/docs/inbox" },
  { name: "드림", body: "쌓인 기억을 주제별 페이지로 알아서 정리합니다", href: "/docs/dream" },
];

/**
 * The two plans are for the service we host. Self-hosting is free with every feature, and
 * every install serves this page too, so it always says which of the two a price is for.
 */
export default function PricingPage() {
  return (
    <>
      <PageBanner
        title={["기억은 무료,", "PRO는 곧 엽니다"]}
        lead="설치 없이 쓰는 folio 서비스의 요금입니다. 내 서버에 직접 설치하면 우편함과 드림까지 모두 무료입니다."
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
          <Note>새 가입은 아직 열지 않았습니다.</Note>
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
          <Note>아직 신청이나 결제를 받지 않습니다.</Note>
        </Plan>

        <section aria-label="직접 설치" className={cn(CARD, "flex flex-wrap items-center gap-x-8 gap-y-6 p-6 md:col-span-2 md:p-8")}>
          <div className="mr-auto">
            <h2 className="font-pixel text-[24px] leading-[1.35] font-bold">내 서버에 설치하면 모두 무료</h2>
            <p className="mt-2 text-[15px] leading-6 text-fg-muted">
              기억, 우편함, 드림을 제한 없이 씁니다. AI 회사에 내는 사용료는 따로 듭니다.
            </p>
          </div>
          <PixelLink href="/docs/quickstart">설치하기</PixelLink>
        </section>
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

function Note({ children }: { children: ReactNode }) {
  return <p className="mt-auto pt-8 text-[15px] leading-6 text-fg-muted">{children}</p>;
}

function Feature({ children }: { children: ReactNode }) {
  return (
    <li className="flex gap-2.5 text-[15px] leading-6">
      <Check aria-hidden className="mt-1 size-4 shrink-0 text-brand" />
      <span>{children}</span>
    </li>
  );
}
