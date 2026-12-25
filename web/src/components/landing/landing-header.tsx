import Link from "next/link";

import { Wordmark } from "@/components/app/brand";
import type { LandingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import { cn } from "@/lib/utils";

import { LanguageButton } from "./language-button";
import { PixelLink, WRAP } from "./parts";

const LINK = "pixel-focus py-2 whitespace-nowrap hover:underline hover:underline-offset-4";

/** Over the evening sky. The section links are left out on phones, where the page is a short scroll. */
export function LandingHeader({ locale, text }: { locale: Locale; text: LandingText["nav"] }) {
  const sections = [
    ["#paths", text.paths],
    ["#library", text.library],
    ["#inbox", text.inbox],
    ["#benchmark", text.benchmark],
    ["#install", text.install],
    ["/docs", text.docs],
  ];
  return (
    <header className="absolute inset-x-0 top-0 z-10">
      <div className={cn(WRAP, "flex h-[76px] items-center gap-4 text-[15px] md:gap-6")}>
        <Link href="/" aria-label={text.home} className="pixel-focus mr-auto lg:mr-4">
          <Wordmark />
        </Link>
        <nav aria-label={text.label} className="mr-auto hidden lg:block">
          <ul className="flex gap-6 xl:gap-7">
            {sections.map(([href, label]) => (
              <li key={href}>
                <Link href={href} className={LINK}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <LanguageButton locale={locale} />
        <Link href="/login" className={LINK}>
          {text.signIn}
        </Link>
        <PixelLink href="#install" small className="max-md:hidden">
          {text.install}
        </PixelLink>
      </div>
    </header>
  );
}
