import Link from "next/link";

import { WRAP } from "@/components/landing/parts";
import { landingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import { GITHUB_URL } from "@/lib/site/menu";
import { cn } from "@/lib/utils";

/** The ground under every public page. */
export function SiteFooter({ locale = "ko" }: { locale?: Locale }) {
  const text = landingText(locale).footer;
  const links = [
    ["/docs", text.docs],
    ["/use-cases", text.useCases],
    ["/pricing", text.pricing],
    ["/docs/security", text.security],
    ["/status", text.status],
    [GITHUB_URL, "GitHub"],
  ];
  return (
    <footer className="bg-[#173a2a] py-10 text-lg text-paper">
      <div className={cn(WRAP, "flex flex-wrap gap-x-7 gap-y-3")}>
        <p className="mr-auto text-lg text-paper">{text.license}</p>
        <nav aria-label={text.label}>
          <ul className="flex flex-wrap gap-x-7 gap-y-2">
            {links.map(([href, label]) => (
              <li key={href}>
                <Link href={href} className="pixel-focus hover:underline hover:underline-offset-4">
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </footer>
  );
}
