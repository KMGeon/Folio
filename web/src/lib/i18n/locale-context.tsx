"use client";

import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import koKR from "@astryxdesign/core/locales/ko-KR.generated.js";
import { createContext, useContext, useEffect, type ReactNode } from "react";

import type { Locale } from "./locale";

/** Korean unless a page says otherwise: the signed-in screens have no other language yet. */
const LocaleContext = createContext<Locale>("ko");

export function useLocale(): Locale {
  return useContext(LocaleContext);
}

const DESIGN_SYSTEM = { en: "en-US", ko: "ko-KR" } as const;
const MESSAGES = { "ko-KR": koKR };

/** The language of everything inside: our own words, the design system's, and `<html lang>` while it is on screen. */
export function LocaleProvider({ locale, children }: { locale: Locale; children: ReactNode }) {
  useEffect(() => {
    const html = document.documentElement;
    const before = html.lang;
    html.lang = locale;
    return () => {
      html.lang = before;
    };
  }, [locale]);
  return (
    <LocaleContext value={locale}>
      <InternationalizationProvider locale={DESIGN_SYSTEM[locale]} messages={MESSAGES}>
        {children}
      </InternationalizationProvider>
    </LocaleContext>
  );
}
