import type { Metadata } from "next";
import Link from "next/link";

import { DOC_GROUPS } from "@/lib/site/docs";

export const metadata: Metadata = { title: "문서", description: "folio 설치, 연결, 사용법" };

export default function DocsPage() {
  return (
    <>
      <h1 className="text-[26px] leading-[1.3] font-bold">문서</h1>
      <p className="mt-2 max-w-xl text-base text-fg-muted">
        처음이라면{" "}
        <Link href="/docs/quickstart" className="font-medium text-brand underline underline-offset-2">
          빠른 시작
        </Link>
        부터 보세요. 서버를 띄우고 에이전트 하나를 붙이는 데까지 안내합니다.
      </p>
      {DOC_GROUPS.map((group) => (
        <section key={group.title} className="mt-10">
          <h2 className="border-b border-line pb-2 text-lg font-bold">{group.title}</h2>
          <ul className="grid gap-x-10 sm:grid-cols-2">
            {group.items.map((item) => (
              <li key={item.href} className="border-b border-line">
                <Link href={item.href} className="group block py-4">
                  <span className="text-base font-medium underline-offset-2 group-hover:underline">{item.label}</span>
                  <span className="mt-1 block text-sm text-fg-muted">{item.description}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
