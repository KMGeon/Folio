import { notFound } from "next/navigation";

import { pixelFonts } from "@/app/pixel-font";
import { isLocale, LOCALES } from "@/lib/i18n/locale";
import { LocaleProvider } from "@/lib/i18n/locale-context";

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
      <div data-pixel lang={locale} className={pixelFonts}>
        {children}
      </div>
    </LocaleProvider>
  );
}
