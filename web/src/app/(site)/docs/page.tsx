import { ArrowRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { docIcon } from "@/lib/site/doc-icons";
import { DOC_TABS, docLink, tabLinks } from "@/lib/site/docs";

export const metadata: Metadata = { title: "문서", description: "folio 설치, 연결, 사용법" };

const FIRST = ["quickstart", "claude-code", "how-it-works"].map(docLink);

export default function DocsPage() {
  return (
    <>
      <h1 className="text-[26px] leading-[1.3] font-bold lg:text-[32px]">Folio 문서</h1>
      <p className="mt-3 max-w-xl text-lg text-fg-muted">
        서버를 띄우고, 에이전트를 붙이고, 기억이 어떻게 도는지 봅니다. 로그인하지 않아도 모두 읽을 수 있습니다.
      </p>

      <ul className="mt-8 grid gap-3 md:grid-cols-3">
        {FIRST.map((item) => {
          const Icon = docIcon(item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                className="group flex h-full flex-col rounded-xl border border-line p-5 outline-none transition-colors hover:border-fg focus-visible:ring-2 focus-visible:ring-fg"
              >
                <Icon aria-hidden className="size-5 text-brand" />
                <span className="mt-4 flex items-center gap-1.5 text-lg font-bold">
                  {item.label}
                  <ArrowRight aria-hidden className="size-4 text-fg-muted transition-transform group-hover:translate-x-0.5" />
                </span>
                <span className="mt-1 text-base text-fg-muted">{item.description}</span>
              </Link>
            </li>
          );
        })}
      </ul>

      {DOC_TABS.map((tab) => (
        <section key={tab.key} className="mt-12">
          <h2 className="text-lg font-bold">{tab.label}</h2>
          <p className="mt-0.5 border-b border-fg pb-3 text-base text-fg-muted">{tab.description}</p>
          <ul className="grid gap-x-10 sm:grid-cols-2">
            {tabLinks(tab).map((item) => (
              <li key={item.href} className="border-b border-line">
                <Link href={item.href} className="group block py-3.5">
                  <span className="text-base font-medium underline-offset-2 group-hover:underline">{item.label}</span>
                  <span className="mt-0.5 block text-sm text-fg-muted">{item.description}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
