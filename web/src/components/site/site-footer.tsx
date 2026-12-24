import Link from "next/link";

import { GITHUB_URL } from "@/lib/site/menu";

const LINKS = [
  { href: "/docs", label: "문서" },
  { href: "/use-cases", label: "쓰임새" },
  { href: "/docs/security", label: "보안과 개인정보" },
  { href: "/status", label: "상태" },
  { href: GITHUB_URL, label: "GitHub" },
];

export function SiteFooter() {
  return (
    <footer className="border-t border-line">
      <div className="mx-auto flex max-w-[1200px] flex-wrap items-center gap-x-6 gap-y-3 px-4 py-8 text-sm text-fg-muted md:px-6">
        <p className="mr-auto">folio는 Apache 2.0 라이선스의 오픈소스입니다.</p>
        <nav aria-label="바닥 메뉴">
          <ul className="flex flex-wrap gap-x-5 gap-y-2">
            {LINKS.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className="hover:text-fg">
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </footer>
  );
}
