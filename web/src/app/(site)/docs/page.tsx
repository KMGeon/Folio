import type { Metadata } from "next";
import Link from "next/link";

import { CARD_LINK, PixelLink, TextLink, WRAP } from "@/components/landing/parts";
import { BookShelf } from "@/components/site/book-shelf";
import { PageBanner } from "@/components/site/page-banner";
import { docIcon } from "@/lib/site/doc-icons";
import { DOC_TABS, docLink, tabLinks } from "@/lib/site/docs";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "문서", description: "folio 설치, 연결, 사용법" };

const FIRST = ["quickstart", "claude-code", "how-it-works"].map(docLink);

export default function DocsPage() {
  return (
    <>
      <PageBanner
        title={["Folio 문서"]}
        lead="서버를 띄우고, 에이전트를 붙이고, 기억이 어떻게 도는지 봅니다. 로그인하지 않아도 모두 읽을 수 있습니다."
        scene="docs"
        picture="나무 도서관에서 책 더미로 글을 나르는 다람쥐와, 그 글을 읽는 에이전트"
      >
        <PixelLink href="/docs/quickstart">
          빠른 시작
        </PixelLink>
        <TextLink href="/docs/introduction">Folio가 처음이라면</TextLink>
      </PageBanner>

      <div className={WRAP}>
        <h2 className="mt-14 font-pixel text-[30px] leading-[1.3] font-bold">먼저 읽을 것</h2>
        <ul className="mt-5 grid gap-4 md:grid-cols-3">
          {FIRST.map((item) => {
            const Icon = docIcon(item.href);
            return (
              <li key={item.href}>
                <Link href={item.href} className={cn(CARD_LINK, "flex h-full flex-col p-5")}>
                  <Icon aria-hidden className="size-6 text-brand" />
                  <span className="mt-4 text-[18px] leading-6 font-bold">{item.label}</span>
                  <span className="mt-1 text-lg text-fg-muted">{item.description}</span>
                </Link>
              </li>
            );
          })}
        </ul>

        <h2 className="mt-16 font-pixel text-[30px] leading-[1.3] font-bold">서가에서 고르기</h2>
        <div className="mt-6 gap-x-12 md:columns-2">
          {DOC_TABS.map((tab, i) => {
            const links = tabLinks(tab);
            return (
              <section key={tab.key} className="break-inside-avoid pb-12" aria-labelledby={`shelf-${tab.key}`}>
                <BookShelf count={links.length} seed={i} />
                <h3 id={`shelf-${tab.key}`} className="mt-4 font-pixel text-[24px] leading-[1.3] font-bold">
                  {tab.label}
                </h3>
                <p className="mt-1 text-lg text-fg-muted">{tab.description}</p>
                <ul className="mt-3">
                  {links.map((item) => (
                    <li key={item.href}>
                      <Link
                        href={item.href}
                        className="pixel-focus grid gap-x-4 border-b-2 border-line py-2.5 hover:bg-moss sm:grid-cols-[190px_1fr] sm:px-2"
                      >
                        <span className="text-lg font-semibold">{item.label}</span>
                        <span className="text-base leading-[22px] text-fg-muted">{item.description}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      </div>
    </>
  );
}
