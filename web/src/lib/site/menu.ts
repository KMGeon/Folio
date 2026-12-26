export const GITHUB_URL = "https://github.com/KMGeon/Folio";

/** The menu above every public page, the same words in either language. The rest is in the footer and the docs' tabs. */
export const SITE_MENU = [
  { label: "Home", href: "/" },
  { label: "Price", href: "/pricing" },
  { label: "Docs", href: "/docs" },
] as const;

/** The landing page's first install button. Once it is off the screen, a phone's header offers its own. */
export const HERO_ACTION = "hero-action";
