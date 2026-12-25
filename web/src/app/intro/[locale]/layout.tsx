import localFont from "next/font/local";
import { notFound } from "next/navigation";

import { isLocale, LOCALES } from "@/lib/i18n/locale";
import { LocaleProvider } from "@/lib/i18n/locale-context";

/** Pixel type for the headlines, Hangul and Latin. Drawn on a 12px grid: use sizes near its multiples. */
const galmuri = localFont({
  src: "../../../assets/fonts/Galmuri11-Bold.woff2",
  variable: "--font-galmuri",
  weight: "700",
  display: "swap",
});

export function generateStaticParams() {
  return LOCALES.map((locale) => ({ locale }));
}

/**
 * The landing page and the sign-in screen, prerendered once per language. Nobody sees this
 * address: the proxy answers `/` and `/login` with the copy in the visitor's language.
 */
export default async function IntroLayout({ children, params }: LayoutProps<"/intro/[locale]">) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return (
    <LocaleProvider locale={locale}>
      <div lang={locale} className={galmuri.variable}>
        {children}
      </div>
    </LocaleProvider>
  );
}
