/** The languages of the pages anyone can open: the landing page and the sign-in screen. */
export const LOCALES = ["en", "ko"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "en";

/** Remembers the language a visitor picked by hand; it wins over the browser's. */
export const LOCALE_COOKIE = "folio_locale";

export function isLocale(value: string | null | undefined): value is Locale {
  return (LOCALES as readonly string[]).includes(value ?? "");
}

/** The first language in an `Accept-Language` header that we have, by the browser's own order of preference. */
function fromHeader(header: string | null | undefined): Locale | undefined {
  return (header ?? "")
    .split(",")
    .map((part) => {
      const [tag, ...params] = part.trim().toLowerCase().split(";");
      const q = params.map((p) => p.trim()).find((p) => p.startsWith("q="));
      return { language: tag.split("-")[0], weight: q ? Number(q.slice(2)) || 0 : 1 };
    })
    .filter(({ weight }) => weight > 0)
    .sort((a, b) => b.weight - a.weight)
    .map(({ language }) => language)
    .find(isLocale);
}

/** The visitor's own choice, then the browser's languages, then English. */
export function chooseLocale(cookie: string | undefined, acceptLanguage: string | null | undefined): Locale {
  return isLocale(cookie) ? cookie : (fromHeader(acceptLanguage) ?? DEFAULT_LOCALE);
}

/** Pages with one prerendered copy per language. The address in the browser stays the same. */
const LOCALIZED: Record<string, (locale: Locale) => string> = {
  "/": (locale) => `/intro/${locale}`,
  "/login": (locale) => `/intro/${locale}/login`,
};

/** Where the copy in this language lives, or null when the page has only one language. */
export function localizedPath(pathname: string, locale: Locale): string | null {
  return Object.hasOwn(LOCALIZED, pathname) ? LOCALIZED[pathname](locale) : null;
}
