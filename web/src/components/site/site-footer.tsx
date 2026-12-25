import Link from "next/link";

import { Wordmark } from "@/components/app/brand";
import { PixelLink, WRAP } from "@/components/landing/parts";
import { landingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import { GITHUB_URL } from "@/lib/site/menu";
import { cn } from "@/lib/utils";

import { FooterStage } from "./footer-stage";

/** The ground under every public page. The space at the bottom is where the picture spells the name. */
export function SiteFooter({ locale = "ko" }: { locale?: Locale }) {
  const { nav, footer: text } = landingText(locale);
  const groups = [
    {
      title: text.tour,
      links: [
        ["/#paths", nav.paths],
        ["/#inbox", nav.inbox],
        ["/#benchmark", nav.benchmark],
      ],
    },
    {
      title: text.docs,
      links: [
        ["/docs", text.allDocs],
        ["/docs/how-it-works", text.howItWorks],
        ["/docs/selfhost", text.selfhost],
        ["/docs/api", text.api],
        ["/use-cases", text.useCases],
        ["/pricing", text.pricing],
      ],
    },
    {
      title: text.project,
      links: [
        [GITHUB_URL, "GitHub"],
        ["/docs/changelog", text.changelog],
        ["/docs/security", text.security],
        ["/status", text.status],
      ],
    },
  ];
  return (
    <FooterStage>
      <div className={cn(WRAP, "pt-14 pb-[252px] text-[15px] leading-6 md:pt-20 md:pb-[560px]")}>
        <div className="grid gap-x-8 gap-y-12 lg:grid-cols-[5fr_7fr]">
          <div>
            <Link href="/" aria-label={nav.home} className="pixel-focus inline-block">
              <Wordmark />
            </Link>
            <p className="mt-4 mb-6 max-w-[24em] text-[15px] leading-6 text-[#c9d8c4]">{text.lead}</p>
            <PixelLink href="/docs/quickstart">{text.start}</PixelLink>
          </div>
          <nav aria-label={text.label} className="grid grid-cols-2 gap-x-8 gap-y-10 sm:grid-cols-3">
            {groups.map(({ title, links }) => (
              <div key={title}>
                <h2 className="font-pixel text-[18px] leading-6 font-bold text-[#c4f27a]">{title}</h2>
                <ul className="mt-3">
                  {links.map(([href, label]) => (
                    <li key={href}>
                      <Link
                        href={href}
                        className="pixel-focus inline-block py-1 text-[#e6ead2] hover:text-paper hover:underline hover:underline-offset-4"
                      >
                        {label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
        </div>
      </div>
    </FooterStage>
  );
}
