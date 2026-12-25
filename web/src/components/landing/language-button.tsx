"use client";

import { Languages } from "lucide-react";

import { cn } from "@/lib/utils";
import { LOCALE_COOKIE, type Locale } from "@/lib/i18n/locale";

const OTHER: Record<Locale, { locale: Locale; name: string }> = {
  en: { locale: "ko", name: "한국어" },
  ko: { locale: "en", name: "English" },
};
const YEAR = 60 * 60 * 24 * 365;

/** Switches to the other language, named in that language, and keeps the choice in this browser for a year. */
export function LanguageButton({ locale, className }: { locale: Locale; className?: string }) {
  const { locale: next, name } = OTHER[locale];
  return (
    <button
      type="button"
      lang={next}
      onClick={() => {
        document.cookie = `${LOCALE_COOKIE}=${next}; path=/; max-age=${YEAR}; samesite=lax`;
        // The proxy picks the copy, so the page has to be asked for again.
        window.location.reload();
      }}
      className={cn("pixel-focus inline-flex cursor-pointer items-center gap-1.5 py-2 whitespace-nowrap", className)}
    >
      <Languages aria-hidden className="size-4" />
      {name}
    </button>
  );
}
